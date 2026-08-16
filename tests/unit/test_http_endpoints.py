from __future__ import annotations

from fastapi.testclient import TestClient
import pytest

from sqlalchemy import select

from application.db import DatabaseManager
from application.models import ChatOutboxModel
from application.rate_limit import SlidingWindowRateLimiter
from domain.entities import AuthUser, RelationAccess
from presentation.http.main import app


client: TestClient
RELATIONS: dict[tuple[str, str], RelationAccess] = {}


def auth_as(user_id: str) -> dict[str, str]:
    return {"Authorization": f"Bearer {user_id}"}


def allow_pair(trainer_user_id: str, client_user_id: str, relation_id: str, *, allowed: bool = True, status: str = "active") -> None:
    RELATIONS[(trainer_user_id, client_user_id)] = RelationAccess(
        allowed=allowed,
        relation_id=relation_id,
        status=status,
    )


@pytest.fixture(autouse=True)
def setup_client(monkeypatch: pytest.MonkeyPatch) -> TestClient:
    RELATIONS.clear()

    def fake_get_current_user(_self: object, access_token: str) -> AuthUser:
        role = "trainer" if access_token.startswith("trainer") else "client"
        return AuthUser(user_id=access_token, tenant_id="marketplace", role=role)

    def fake_check_relation_access(_self: object, trainer_user_id: str, client_user_id: str) -> RelationAccess:
        return RELATIONS.get((trainer_user_id, client_user_id), RelationAccess(False, None, None))

    monkeypatch.setattr("application.gateways.AuthGateway.get_current_user", fake_get_current_user)
    monkeypatch.setattr("application.gateways.TenantGateway.check_relation_access", fake_check_relation_access)
    with TestClient(app) as test_client:
        global client
        client = test_client
        yield test_client


def test_health() -> None:
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json() == {"status": "ok"}


def test_ready() -> None:
    response = client.get("/ready")
    assert response.status_code == 200
    assert response.json() == {"status": "ready"}


def test_get_or_create_requires_active_relation() -> None:
    response = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_1"),
        json={"peer_user_id": "client_1"},
    )
    assert response.status_code == 403


def test_send_list_read_unread_and_idempotent_send() -> None:
    allow_pair("trainer_2", "client_2", "rel_2")

    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_2"),
        json={"peer_user_id": "client_2"},
    )
    assert created.status_code == 200
    conversation_id = created.json()["conversation_id"]
    assert created.json()["can_send"] is True

    first = client.post(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("trainer_2"),
        json={"body": "Привет", "client_message_id": "msg-1"},
    )
    assert first.status_code == 201
    assert first.json()["body"] == "Привет"
    assert first.json()["status"] in {"sent", "delivered"}
    message_id = first.json()["message_id"]

    duplicate = client.post(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("trainer_2"),
        json={"body": "Привет", "client_message_id": "msg-1"},
    )
    assert duplicate.status_code == 201
    assert duplicate.json()["message_id"] == message_id

    unread = client.get("/api/v1/messages/unread-count", headers=auth_as("client_2"))
    assert unread.status_code == 200
    assert unread.json()["unread_count"] == 1

    inbox = client.get("/api/v1/messages/conversations", headers=auth_as("client_2"))
    assert inbox.status_code == 200
    assert len(inbox.json()) == 1
    assert inbox.json()[0]["unread_count"] == 1
    assert inbox.json()[0]["last_message"]["body"] == "Привет"

    history = client.get(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("client_2"),
    )
    assert history.status_code == 200
    assert len(history.json()["items"]) == 1
    assert history.json()["items"][0]["status"] == "delivered"

    read = client.post(
        f"/api/v1/messages/conversations/{conversation_id}/read",
        headers=auth_as("client_2"),
    )
    assert read.status_code == 200
    assert read.json()["unread_count"] == 0

    unread_after = client.get("/api/v1/messages/unread-count", headers=auth_as("client_2"))
    assert unread_after.json()["unread_count"] == 0

    db = DatabaseManager(__import__("os").environ["DATABASE_URL"])
    session = db.create_session()
    try:
        events = list(session.scalars(select(ChatOutboxModel)).all())
        assert len(events) == 1
        assert events[0].event_type == "message_sent"
        assert "trainer_2" in events[0].payload_json
    finally:
        session.close()
        db.dispose()


def test_client_unread_stays_after_list_and_trainer_read() -> None:
    allow_pair("trainer_unread", "client_unread", "rel_unread")
    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_unread"),
        json={"peer_user_id": "client_unread"},
    )
    conversation_id = created.json()["conversation_id"]
    for index in range(2):
        sent = client.post(
            f"/api/v1/messages/conversations/{conversation_id}/messages",
            headers=auth_as("trainer_unread"),
            json={"body": f"ping-{index}", "client_message_id": f"unread-{index}"},
        )
        assert sent.status_code == 201

    trainer_inbox = client.get("/api/v1/messages/conversations", headers=auth_as("trainer_unread"))
    assert trainer_inbox.status_code == 200
    client.post(f"/api/v1/messages/conversations/{conversation_id}/read", headers=auth_as("trainer_unread"))

    client_inbox = client.get("/api/v1/messages/conversations", headers=auth_as("client_unread"))
    assert client_inbox.status_code == 200
    assert client_inbox.json()[0]["unread_count"] == 2
    unread = client.get("/api/v1/messages/unread-count", headers=auth_as("client_unread"))
    assert unread.json()["unread_count"] == 2


def test_cannot_read_foreign_conversation() -> None:
    allow_pair("trainer_3", "client_3", "rel_3")
    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_3"),
        json={"peer_user_id": "client_3"},
    )
    conversation_id = created.json()["conversation_id"]
    denied = client.get(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("client_other"),
    )
    assert denied.status_code == 403


def test_send_forbidden_when_relation_ended() -> None:
    allow_pair("trainer_4", "client_4", "rel_4")
    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_4"),
        json={"peer_user_id": "client_4"},
    )
    conversation_id = created.json()["conversation_id"]
    allow_pair("trainer_4", "client_4", "rel_4", allowed=False, status="ended")
    denied = client.post(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("trainer_4"),
        json={"body": "ещё одно", "client_message_id": "msg-ended"},
    )
    assert denied.status_code == 403

    history = client.get(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("client_4"),
    )
    assert history.status_code == 200


def test_cursor_pagination() -> None:
    allow_pair("trainer_5", "client_5", "rel_5")
    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_5"),
        json={"peer_user_id": "client_5"},
    )
    conversation_id = created.json()["conversation_id"]
    for index in range(3):
        sent = client.post(
            f"/api/v1/messages/conversations/{conversation_id}/messages",
            headers=auth_as("trainer_5"),
            json={"body": f"m{index}", "client_message_id": f"c-{index}"},
        )
        assert sent.status_code == 201

    page = client.get(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("client_5"),
        params={"limit": 2},
    )
    assert page.status_code == 200
    assert len(page.json()["items"]) == 2
    assert page.json()["next_cursor"]
    older = client.get(
        f"/api/v1/messages/conversations/{conversation_id}/messages",
        headers=auth_as("client_5"),
        params={"limit": 2, "cursor": page.json()["next_cursor"]},
    )
    assert older.status_code == 200
    assert len(older.json()["items"]) == 1
    assert older.json()["items"][0]["body"] == "m0"


def test_websocket_receives_new_message() -> None:
    allow_pair("trainer_6", "client_6", "rel_6")
    created = client.post(
        "/api/v1/messages/conversations",
        headers=auth_as("trainer_6"),
        json={"peer_user_id": "client_6"},
    )
    conversation_id = created.json()["conversation_id"]
    with client.websocket_connect("/api/v1/messages/ws?token=client_6") as websocket:
        sent = client.post(
            f"/api/v1/messages/conversations/{conversation_id}/messages",
            headers=auth_as("trainer_6"),
            json={"body": "live", "client_message_id": "live-1"},
        )
        assert sent.status_code == 201
        event = websocket.receive_json()
        assert event["type"] == "message.created"
        assert event["message"]["body"] == "live"


def test_rate_limiter_blocks_after_limit() -> None:
    limiter = SlidingWindowRateLimiter(limit_per_minute=2)
    assert limiter.allow("user") is True
    assert limiter.allow("user") is True
    assert limiter.allow("user") is False

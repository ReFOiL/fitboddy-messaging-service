from __future__ import annotations

from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
import json
from threading import Lock
from urllib import error, parse, request

from application.errors import IntegrationError, UnauthorizedError
from domain.entities import AuthUser, RelationAccess


@dataclass
class _CacheEntry:
    value: RelationAccess
    expires_at: datetime


class AuthGateway:
    def __init__(self, auth_service_url: str, timeout_seconds: float) -> None:
        self._auth_service_url = auth_service_url.rstrip("/")
        self._timeout_seconds = timeout_seconds

    def get_current_user(self, access_token: str) -> AuthUser:
        req = request.Request(
            f"{self._auth_service_url}/api/v1/auth/me",
            headers={"Authorization": f"Bearer {access_token}"},
            method="GET",
        )
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except error.HTTPError as exc:
            if exc.code == 401:
                raise UnauthorizedError("invalid access token") from exc
            raise UnauthorizedError("auth-service unavailable") from exc
        except (error.URLError, json.JSONDecodeError) as exc:
            raise UnauthorizedError("auth-service unavailable") from exc
        return AuthUser(user_id=body["user_id"], tenant_id=body["tenant_id"], role=body["role"])


class TenantGateway:
    def __init__(
        self,
        tenant_service_url: str,
        service_token: str,
        timeout_seconds: float,
        cache_ttl_seconds: int,
    ) -> None:
        self._tenant_service_url = tenant_service_url.rstrip("/")
        self._service_token = service_token
        self._timeout_seconds = timeout_seconds
        self._cache_ttl_seconds = cache_ttl_seconds
        self._cache: dict[tuple[str, str], _CacheEntry] = {}
        self._lock = Lock()

    def check_relation_access(self, trainer_user_id: str, client_user_id: str) -> RelationAccess:
        cache_key = (trainer_user_id, client_user_id)
        now = datetime.now(UTC)
        if self._cache_ttl_seconds > 0:
            with self._lock:
                cached = self._cache.get(cache_key)
                if cached is not None and cached.expires_at > now:
                    return cached.value

        query = parse.urlencode({"trainer_user_id": trainer_user_id, "client_user_id": client_user_id})
        headers = {}
        if self._service_token:
            headers["X-Service-Token"] = self._service_token
        req = request.Request(
            f"{self._tenant_service_url}/api/v1/marketplace/internal/relations/access?{query}",
            headers=headers,
            method="GET",
        )
        try:
            with request.urlopen(req, timeout=self._timeout_seconds) as response:
                body = json.loads(response.read().decode("utf-8"))
        except (error.URLError, error.HTTPError, json.JSONDecodeError) as exc:
            raise IntegrationError("tenant-service unavailable") from exc

        access = RelationAccess(
            allowed=bool(body.get("allowed")),
            relation_id=body.get("relation_id") if isinstance(body.get("relation_id"), str) else None,
            status=body.get("status") if isinstance(body.get("status"), str) else None,
        )
        if self._cache_ttl_seconds > 0:
            with self._lock:
                self._cache[cache_key] = _CacheEntry(
                    value=access,
                    expires_at=now + timedelta(seconds=self._cache_ttl_seconds),
                )
        return access

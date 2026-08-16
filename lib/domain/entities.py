from dataclasses import dataclass
from datetime import datetime


@dataclass(frozen=True)
class AuthUser:
    user_id: str
    tenant_id: str
    role: str


@dataclass(frozen=True)
class RelationAccess:
    allowed: bool
    relation_id: str | None
    status: str | None


@dataclass(frozen=True)
class ChatMessage:
    message_id: str
    conversation_id: str
    sender_user_id: str
    body: str
    status: str
    client_message_id: str
    created_at: datetime


@dataclass(frozen=True)
class ChatConversation:
    conversation_id: str
    relation_id: str
    trainer_user_id: str
    client_user_id: str
    last_message: ChatMessage | None
    unread_count: int
    can_send: bool
    last_message_at: datetime | None
    created_at: datetime
    updated_at: datetime


@dataclass(frozen=True)
class MessagePage:
    items: list[ChatMessage]
    next_cursor: str | None


@dataclass(frozen=True)
class UnreadCount:
    unread_count: int

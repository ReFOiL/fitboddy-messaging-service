from datetime import datetime

from pydantic import BaseModel, Field


class HealthResponse(BaseModel):
    status: str


class CreateConversationRequest(BaseModel):
    peer_user_id: str = Field(min_length=1, max_length=64)


class SendMessageRequest(BaseModel):
    body: str = Field(min_length=1, max_length=4000)
    client_message_id: str = Field(min_length=1, max_length=64)


class MessageResponse(BaseModel):
    message_id: str
    conversation_id: str
    sender_user_id: str
    body: str
    status: str
    client_message_id: str
    created_at: datetime


class ConversationResponse(BaseModel):
    conversation_id: str
    relation_id: str
    trainer_user_id: str
    client_user_id: str
    last_message: MessageResponse | None = None
    unread_count: int
    can_send: bool
    last_message_at: datetime | None = None
    created_at: datetime
    updated_at: datetime


class MessagePageResponse(BaseModel):
    items: list[MessageResponse] = Field(default_factory=list)
    next_cursor: str | None = None


class UnreadCountResponse(BaseModel):
    unread_count: int

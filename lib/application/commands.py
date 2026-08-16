from dataclasses import dataclass


@dataclass(frozen=True)
class GetOrCreateConversationCommand:
    acting_user_id: str
    acting_role: str
    peer_user_id: str


@dataclass(frozen=True)
class ListConversationsCommand:
    acting_user_id: str
    acting_role: str


@dataclass(frozen=True)
class ListMessagesCommand:
    acting_user_id: str
    conversation_id: str
    cursor: str | None
    limit: int


@dataclass(frozen=True)
class SendMessageCommand:
    acting_user_id: str
    acting_role: str
    conversation_id: str
    body: str
    client_message_id: str


@dataclass(frozen=True)
class MarkReadCommand:
    acting_user_id: str
    conversation_id: str


@dataclass(frozen=True)
class GetUnreadCountCommand:
    acting_user_id: str

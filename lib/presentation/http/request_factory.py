from application.commands import (
    GetOrCreateConversationCommand,
    GetUnreadCountCommand,
    ListConversationsCommand,
    ListMessagesCommand,
    MarkReadCommand,
    SendMessageCommand,
)
from domain.entities import AuthUser
from presentation.http.schemas import CreateConversationRequest, SendMessageRequest


class MessagingRequestFactory:
    @staticmethod
    def to_get_or_create_command(user: AuthUser, payload: CreateConversationRequest) -> GetOrCreateConversationCommand:
        return GetOrCreateConversationCommand(
            acting_user_id=user.user_id,
            acting_role=user.role,
            peer_user_id=payload.peer_user_id,
        )

    @staticmethod
    def to_list_conversations_command(user: AuthUser) -> ListConversationsCommand:
        return ListConversationsCommand(acting_user_id=user.user_id, acting_role=user.role)

    @staticmethod
    def to_list_messages_command(
        user: AuthUser,
        conversation_id: str,
        cursor: str | None,
        limit: int,
    ) -> ListMessagesCommand:
        return ListMessagesCommand(
            acting_user_id=user.user_id,
            conversation_id=conversation_id,
            cursor=cursor,
            limit=limit,
        )

    @staticmethod
    def to_send_message_command(user: AuthUser, conversation_id: str, payload: SendMessageRequest) -> SendMessageCommand:
        return SendMessageCommand(
            acting_user_id=user.user_id,
            acting_role=user.role,
            conversation_id=conversation_id,
            body=payload.body,
            client_message_id=payload.client_message_id,
        )

    @staticmethod
    def to_mark_read_command(user: AuthUser, conversation_id: str) -> MarkReadCommand:
        return MarkReadCommand(acting_user_id=user.user_id, conversation_id=conversation_id)

    @staticmethod
    def to_unread_count_command(user: AuthUser) -> GetUnreadCountCommand:
        return GetUnreadCountCommand(acting_user_id=user.user_id)

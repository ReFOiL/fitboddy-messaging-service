from domain.entities import ChatConversation, ChatMessage, MessagePage, UnreadCount
from presentation.http.schemas import ConversationResponse, MessagePageResponse, MessageResponse, UnreadCountResponse


class MessagingResponseFactory:
    @staticmethod
    def from_message(message: ChatMessage) -> MessageResponse:
        return MessageResponse(
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            sender_user_id=message.sender_user_id,
            body=message.body,
            status=message.status,
            client_message_id=message.client_message_id,
            created_at=message.created_at,
        )

    def from_conversation(self, conversation: ChatConversation) -> ConversationResponse:
        return ConversationResponse(
            conversation_id=conversation.conversation_id,
            relation_id=conversation.relation_id,
            trainer_user_id=conversation.trainer_user_id,
            client_user_id=conversation.client_user_id,
            last_message=self.from_message(conversation.last_message) if conversation.last_message else None,
            unread_count=conversation.unread_count,
            can_send=conversation.can_send,
            last_message_at=conversation.last_message_at,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )

    def from_message_page(self, page: MessagePage) -> MessagePageResponse:
        return MessagePageResponse(
            items=[self.from_message(item) for item in page.items],
            next_cursor=page.next_cursor,
        )

    @staticmethod
    def from_unread_count(count: UnreadCount) -> UnreadCountResponse:
        return UnreadCountResponse(unread_count=count.unread_count)

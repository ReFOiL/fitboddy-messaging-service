from __future__ import annotations

import json
from uuid import uuid4

from sqlalchemy.orm import Session

from application.commands import (
    GetOrCreateConversationCommand,
    GetUnreadCountCommand,
    ListConversationsCommand,
    ListMessagesCommand,
    MarkReadCommand,
    SendMessageCommand,
)
from application.errors import ForbiddenError, NotFoundError, RateLimitError, ValidationError
from application.gateways import TenantGateway
from application.models import (
    ChatConversationModel,
    ChatConversationParticipantModel,
    ChatMessageModel,
    ChatMessageReadModel,
    ChatOutboxModel,
    utc_now,
)
from application.rate_limit import SlidingWindowRateLimiter
from application.realtime import RealtimeBroker
from application.repositories import (
    ConversationRepository,
    MessageReadRepository,
    MessageRepository,
    OutboxRepository,
    ParticipantRepository,
)
from domain.entities import AuthUser, ChatConversation, ChatMessage, MessagePage, RelationAccess, UnreadCount


class MessagingService:
    def __init__(
        self,
        session: Session,
        tenant_gateway: TenantGateway,
        realtime: RealtimeBroker,
        rate_limiter: SlidingWindowRateLimiter,
        message_max_length: int,
    ) -> None:
        self._session = session
        self._tenant_gateway = tenant_gateway
        self._realtime = realtime
        self._rate_limiter = rate_limiter
        self._message_max_length = message_max_length
        self._conversations = ConversationRepository(session)
        self._participants = ParticipantRepository(session)
        self._messages = MessageRepository(session)
        self._reads = MessageReadRepository(session)
        self._outbox = OutboxRepository(session)

    def get_or_create_conversation(self, command: GetOrCreateConversationCommand) -> ChatConversation:
        trainer_user_id, client_user_id = self._pair_from_actor(command.acting_user_id, command.acting_role, command.peer_user_id)
        access = self._tenant_gateway.check_relation_access(trainer_user_id, client_user_id)
        conversation = self._conversations.find_by_pair(trainer_user_id, client_user_id)
        if conversation is None:
            if not access.allowed or not access.relation_id:
                raise ForbiddenError("active trainer-client relation required")
            conversation = self._create_conversation(access.relation_id, trainer_user_id, client_user_id)
            self._session.commit()
        self._mark_delivered(conversation, command.acting_user_id)
        self._session.commit()
        return self._to_conversation(conversation, command.acting_user_id, access)

    def list_conversations(self, command: ListConversationsCommand) -> list[ChatConversation]:
        rows = self._conversations.list_for_user(command.acting_user_id)
        result: list[ChatConversation] = []
        for row in rows:
            self._mark_delivered(row, command.acting_user_id)
            access = self._tenant_gateway.check_relation_access(row.trainer_user_id, row.client_user_id)
            result.append(self._to_conversation(row, command.acting_user_id, access))
        self._session.commit()
        return result

    def list_messages(self, command: ListMessagesCommand) -> MessagePage:
        conversation = self._require_participant(command.conversation_id, command.acting_user_id)
        before = None
        if command.cursor:
            before = self._messages.find_by_id(command.cursor)
            if before is None or before.conversation_id != conversation.conversation_id:
                raise ValidationError("invalid cursor")
        rows = self._messages.list_before(conversation.conversation_id, before=before, limit=command.limit + 1)
        self._mark_delivered(conversation, command.acting_user_id)
        self._session.commit()
        has_more = len(rows) > command.limit
        page_rows = rows[: command.limit]
        page_rows.reverse()
        next_cursor = page_rows[0].message_id if has_more and page_rows else None
        return MessagePage(items=[self._to_message(item) for item in page_rows], next_cursor=next_cursor)

    def send_message(self, command: SendMessageCommand) -> ChatMessage:
        body = command.body.strip()
        if not body:
            raise ValidationError("message body is required")
        if len(body) > self._message_max_length:
            raise ValidationError("message body is too long")
        if not command.client_message_id.strip():
            raise ValidationError("client_message_id is required")
        if not self._rate_limiter.allow(command.acting_user_id):
            raise RateLimitError("message rate limit exceeded")

        conversation = self._require_participant(command.conversation_id, command.acting_user_id)
        access = self._tenant_gateway.check_relation_access(conversation.trainer_user_id, conversation.client_user_id)
        if not access.allowed:
            raise ForbiddenError("conversation is read-only")

        existing = self._messages.find_by_client_message_id(
            conversation.conversation_id, command.acting_user_id, command.client_message_id
        )
        if existing is not None:
            return self._to_message(existing)

        now = utc_now()
        message = self._messages.add(
            ChatMessageModel(
                message_id=str(uuid4()),
                conversation_id=conversation.conversation_id,
                sender_user_id=command.acting_user_id,
                body=body,
                status="sent",
                client_message_id=command.client_message_id,
                created_at=now,
            )
        )
        conversation.last_message_at = now
        conversation.updated_at = now
        self._write_outbox(message, conversation)
        self._session.commit()

        event = {
            "type": "message.created",
            "conversation_id": conversation.conversation_id,
            "message": self._message_payload(message),
        }
        peer_id = self._peer_id(conversation, command.acting_user_id)
        delivered = self._realtime.publish(peer_id, event)
        self._realtime.publish(command.acting_user_id, event)
        if delivered > 0 and message.status == "sent":
            message.status = "delivered"
            self._session.commit()
        return self._to_message(message)

    def mark_read(self, command: MarkReadCommand) -> ChatConversation:
        conversation = self._require_participant(command.conversation_id, command.acting_user_id)
        participant = self._participants.find(conversation.conversation_id, command.acting_user_id)
        if participant is None:
            raise ForbiddenError("not a conversation participant")
        unread = self._messages.list_unread_from_others(conversation.conversation_id, command.acting_user_id)
        now = utc_now()
        last_message = None
        for message in unread:
            if not self._reads.exists(message.message_id, command.acting_user_id):
                self._reads.add(
                    ChatMessageReadModel(
                        read_id=str(uuid4()),
                        message_id=message.message_id,
                        user_id=command.acting_user_id,
                        read_at=now,
                    )
                )
            message.status = "read"
            last_message = message
        if last_message is not None:
            participant.last_read_message_id = last_message.message_id
            participant.last_read_at = now
        elif (latest := self._messages.latest_for_conversation(conversation.conversation_id)) is not None:
            participant.last_read_message_id = latest.message_id
            participant.last_read_at = now
        self._session.commit()

        event = {
            "type": "message.read",
            "conversation_id": conversation.conversation_id,
            "reader_user_id": command.acting_user_id,
        }
        self._realtime.publish(self._peer_id(conversation, command.acting_user_id), event)
        self._realtime.publish(command.acting_user_id, event)
        access = self._tenant_gateway.check_relation_access(conversation.trainer_user_id, conversation.client_user_id)
        return self._to_conversation(conversation, command.acting_user_id, access)

    def unread_count(self, command: GetUnreadCountCommand) -> UnreadCount:
        total = 0
        for conversation in self._conversations.list_for_user(command.acting_user_id):
            participant = self._participants.find(conversation.conversation_id, command.acting_user_id)
            last_read = participant.last_read_message_id if participant else None
            total += self._messages.count_unread(conversation.conversation_id, command.acting_user_id, last_read)
        return UnreadCount(unread_count=total)

    def mark_user_delivered(self, user: AuthUser) -> None:
        for conversation in self._conversations.list_for_user(user.user_id):
            self._mark_delivered(conversation, user.user_id)
        self._session.commit()

    def _create_conversation(self, relation_id: str, trainer_user_id: str, client_user_id: str) -> ChatConversationModel:
        existing = self._conversations.find_by_relation_id(relation_id)
        if existing is not None:
            return existing
        now = utc_now()
        conversation = self._conversations.add(
            ChatConversationModel(
                conversation_id=str(uuid4()),
                relation_id=relation_id,
                trainer_user_id=trainer_user_id,
                client_user_id=client_user_id,
                created_at=now,
                updated_at=now,
            )
        )
        self._participants.add(
            ChatConversationParticipantModel(
                participant_id=str(uuid4()),
                conversation_id=conversation.conversation_id,
                user_id=trainer_user_id,
                role="trainer",
            )
        )
        self._participants.add(
            ChatConversationParticipantModel(
                participant_id=str(uuid4()),
                conversation_id=conversation.conversation_id,
                user_id=client_user_id,
                role="client",
            )
        )
        return conversation

    def _require_participant(self, conversation_id: str, user_id: str) -> ChatConversationModel:
        conversation = self._conversations.find_by_id(conversation_id)
        if conversation is None:
            raise NotFoundError("conversation not found")
        participant = self._participants.find(conversation_id, user_id)
        if participant is None:
            raise ForbiddenError("not a conversation participant")
        return conversation

    def _mark_delivered(self, conversation: ChatConversationModel, recipient_user_id: str) -> None:
        for message in self._messages.list_undelivered_for_recipient(conversation.conversation_id, recipient_user_id):
            message.status = "delivered"

    def _write_outbox(self, message: ChatMessageModel, conversation: ChatConversationModel) -> None:
        payload = {
            "event_type": "message_sent",
            "message_id": message.message_id,
            "conversation_id": conversation.conversation_id,
            "relation_id": conversation.relation_id,
            "sender_user_id": message.sender_user_id,
            "recipient_user_id": self._peer_id(conversation, message.sender_user_id),
            "created_at": message.created_at.isoformat(),
        }
        self._outbox.add(
            ChatOutboxModel(
                event_id=str(uuid4()),
                event_type="message_sent",
                payload_json=json.dumps(payload, ensure_ascii=False),
            )
        )

    def _to_conversation(
        self,
        conversation: ChatConversationModel,
        acting_user_id: str,
        access: RelationAccess,
    ) -> ChatConversation:
        participant = self._participants.find(conversation.conversation_id, acting_user_id)
        last_read = participant.last_read_message_id if participant else None
        latest = self._messages.latest_for_conversation(conversation.conversation_id)
        return ChatConversation(
            conversation_id=conversation.conversation_id,
            relation_id=conversation.relation_id,
            trainer_user_id=conversation.trainer_user_id,
            client_user_id=conversation.client_user_id,
            last_message=self._to_message(latest) if latest else None,
            unread_count=self._messages.count_unread(conversation.conversation_id, acting_user_id, last_read),
            can_send=access.allowed,
            last_message_at=conversation.last_message_at,
            created_at=conversation.created_at,
            updated_at=conversation.updated_at,
        )

    @staticmethod
    def _to_message(message: ChatMessageModel) -> ChatMessage:
        return ChatMessage(
            message_id=message.message_id,
            conversation_id=message.conversation_id,
            sender_user_id=message.sender_user_id,
            body=message.body,
            status=message.status,
            client_message_id=message.client_message_id,
            created_at=message.created_at,
        )

    @staticmethod
    def _message_payload(message: ChatMessageModel) -> dict[str, str]:
        return {
            "message_id": message.message_id,
            "conversation_id": message.conversation_id,
            "sender_user_id": message.sender_user_id,
            "body": message.body,
            "status": message.status,
            "client_message_id": message.client_message_id,
            "created_at": message.created_at.isoformat(),
        }

    @staticmethod
    def _peer_id(conversation: ChatConversationModel, user_id: str) -> str:
        if user_id == conversation.trainer_user_id:
            return conversation.client_user_id
        return conversation.trainer_user_id

    def _pair_from_actor(self, acting_user_id: str, acting_role: str, peer_user_id: str) -> tuple[str, str]:
        if acting_user_id == peer_user_id:
            raise ValidationError("cannot open conversation with yourself")
        if acting_role == "trainer":
            return acting_user_id, peer_user_id
        if acting_role == "client":
            return peer_user_id, acting_user_id
        raise ForbiddenError("unsupported role for messaging")

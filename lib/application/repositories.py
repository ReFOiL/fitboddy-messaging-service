from __future__ import annotations

from sqlalchemy import and_, func, or_, select
from sqlalchemy.orm import Session

from application.models import (
    ChatConversationModel,
    ChatConversationParticipantModel,
    ChatMessageModel,
    ChatMessageReadModel,
    ChatOutboxModel,
)


class ConversationRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, conversation: ChatConversationModel) -> ChatConversationModel:
        self._session.add(conversation)
        self._session.flush()
        return conversation

    def find_by_id(self, conversation_id: str) -> ChatConversationModel | None:
        return self._session.get(ChatConversationModel, conversation_id)

    def find_by_relation_id(self, relation_id: str) -> ChatConversationModel | None:
        statement = select(ChatConversationModel).where(ChatConversationModel.relation_id == relation_id)
        return self._session.scalar(statement)

    def find_by_pair(self, trainer_user_id: str, client_user_id: str) -> ChatConversationModel | None:
        statement = select(ChatConversationModel).where(
            ChatConversationModel.trainer_user_id == trainer_user_id,
            ChatConversationModel.client_user_id == client_user_id,
        )
        return self._session.scalar(statement)

    def list_for_user(self, user_id: str) -> list[ChatConversationModel]:
        statement = (
            select(ChatConversationModel)
            .where(
                or_(
                    ChatConversationModel.trainer_user_id == user_id,
                    ChatConversationModel.client_user_id == user_id,
                )
            )
            .order_by(
                func.coalesce(ChatConversationModel.last_message_at, ChatConversationModel.updated_at).desc(),
                ChatConversationModel.updated_at.desc(),
            )
        )
        return list(self._session.scalars(statement).all())


class ParticipantRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, participant: ChatConversationParticipantModel) -> ChatConversationParticipantModel:
        self._session.add(participant)
        self._session.flush()
        return participant

    def find(self, conversation_id: str, user_id: str) -> ChatConversationParticipantModel | None:
        statement = select(ChatConversationParticipantModel).where(
            ChatConversationParticipantModel.conversation_id == conversation_id,
            ChatConversationParticipantModel.user_id == user_id,
        )
        return self._session.scalar(statement)


class MessageRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, message: ChatMessageModel) -> ChatMessageModel:
        self._session.add(message)
        self._session.flush()
        return message

    def find_by_id(self, message_id: str) -> ChatMessageModel | None:
        return self._session.get(ChatMessageModel, message_id)

    def find_by_client_message_id(
        self, conversation_id: str, sender_user_id: str, client_message_id: str
    ) -> ChatMessageModel | None:
        statement = select(ChatMessageModel).where(
            ChatMessageModel.conversation_id == conversation_id,
            ChatMessageModel.sender_user_id == sender_user_id,
            ChatMessageModel.client_message_id == client_message_id,
        )
        return self._session.scalar(statement)

    def latest_for_conversation(self, conversation_id: str) -> ChatMessageModel | None:
        statement = (
            select(ChatMessageModel)
            .where(ChatMessageModel.conversation_id == conversation_id)
            .order_by(ChatMessageModel.created_at.desc(), ChatMessageModel.message_id.desc())
            .limit(1)
        )
        return self._session.scalar(statement)

    def list_before(
        self,
        conversation_id: str,
        *,
        before: ChatMessageModel | None,
        limit: int,
    ) -> list[ChatMessageModel]:
        statement = select(ChatMessageModel).where(ChatMessageModel.conversation_id == conversation_id)
        if before is not None:
            statement = statement.where(
                or_(
                    ChatMessageModel.created_at < before.created_at,
                    and_(
                        ChatMessageModel.created_at == before.created_at,
                        ChatMessageModel.message_id < before.message_id,
                    ),
                )
            )
        statement = statement.order_by(ChatMessageModel.created_at.desc(), ChatMessageModel.message_id.desc()).limit(limit)
        return list(self._session.scalars(statement).all())

    def count_unread(self, conversation_id: str, user_id: str, last_read_message_id: str | None) -> int:
        statement = select(func.count(ChatMessageModel.message_id)).where(
            ChatMessageModel.conversation_id == conversation_id,
            ChatMessageModel.sender_user_id != user_id,
        )
        if last_read_message_id:
            last_read = self.find_by_id(last_read_message_id)
            if last_read is not None:
                statement = statement.where(
                    or_(
                        ChatMessageModel.created_at > last_read.created_at,
                        and_(
                            ChatMessageModel.created_at == last_read.created_at,
                            ChatMessageModel.message_id > last_read.message_id,
                        ),
                    )
                )
        return int(self._session.scalar(statement) or 0)

    def list_unread_from_others(self, conversation_id: str, user_id: str) -> list[ChatMessageModel]:
        statement = select(ChatMessageModel).where(
            ChatMessageModel.conversation_id == conversation_id,
            ChatMessageModel.sender_user_id != user_id,
            ChatMessageModel.status != "read",
        )
        return list(self._session.scalars(statement).all())

    def list_undelivered_for_recipient(self, conversation_id: str, recipient_user_id: str) -> list[ChatMessageModel]:
        statement = select(ChatMessageModel).where(
            ChatMessageModel.conversation_id == conversation_id,
            ChatMessageModel.sender_user_id != recipient_user_id,
            ChatMessageModel.status == "sent",
        )
        return list(self._session.scalars(statement).all())


class MessageReadRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, row: ChatMessageReadModel) -> ChatMessageReadModel:
        self._session.add(row)
        self._session.flush()
        return row

    def exists(self, message_id: str, user_id: str) -> bool:
        statement = select(ChatMessageReadModel.read_id).where(
            ChatMessageReadModel.message_id == message_id,
            ChatMessageReadModel.user_id == user_id,
        )
        return self._session.scalar(statement) is not None


class OutboxRepository:
    def __init__(self, session: Session) -> None:
        self._session = session

    def add(self, event: ChatOutboxModel) -> ChatOutboxModel:
        self._session.add(event)
        self._session.flush()
        return event

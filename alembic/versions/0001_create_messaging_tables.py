"""create messaging tables

Revision ID: 0001
Revises:
Create Date: 2026-08-16
"""
from __future__ import annotations

from alembic import op
import sqlalchemy as sa

revision = "0001"
down_revision = None
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "chat_conversations",
        sa.Column("conversation_id", sa.String(length=36), primary_key=True),
        sa.Column("relation_id", sa.String(length=36), nullable=False),
        sa.Column("trainer_user_id", sa.String(length=64), nullable=False),
        sa.Column("client_user_id", sa.String(length=64), nullable=False),
        sa.Column("last_message_at", sa.DateTime(timezone=False), nullable=True),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("updated_at", sa.DateTime(timezone=False), nullable=False),
    )
    op.create_index("ix_chat_conversations_relation_id", "chat_conversations", ["relation_id"], unique=True)
    op.create_index("ix_chat_conversations_trainer_user_id", "chat_conversations", ["trainer_user_id"])
    op.create_index("ix_chat_conversations_client_user_id", "chat_conversations", ["client_user_id"])

    op.create_table(
        "chat_conversation_participants",
        sa.Column("participant_id", sa.String(length=36), primary_key=True),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("role", sa.String(length=16), nullable=False),
        sa.Column("last_read_message_id", sa.String(length=36), nullable=True),
        sa.Column("last_read_at", sa.DateTime(timezone=False), nullable=True),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.conversation_id"]),
        sa.UniqueConstraint("conversation_id", "user_id", name="uq_chat_participant"),
    )
    op.create_index("ix_chat_conversation_participants_conversation_id", "chat_conversation_participants", ["conversation_id"])
    op.create_index("ix_chat_conversation_participants_user_id", "chat_conversation_participants", ["user_id"])

    op.create_table(
        "chat_messages",
        sa.Column("message_id", sa.String(length=36), primary_key=True),
        sa.Column("conversation_id", sa.String(length=36), nullable=False),
        sa.Column("sender_user_id", sa.String(length=64), nullable=False),
        sa.Column("body", sa.Text(), nullable=False),
        sa.Column("status", sa.String(length=16), nullable=False),
        sa.Column("client_message_id", sa.String(length=64), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.ForeignKeyConstraint(["conversation_id"], ["chat_conversations.conversation_id"]),
        sa.UniqueConstraint("conversation_id", "sender_user_id", "client_message_id", name="uq_chat_client_message"),
    )
    op.create_index("ix_chat_messages_conversation_id", "chat_messages", ["conversation_id"])
    op.create_index("ix_chat_messages_sender_user_id", "chat_messages", ["sender_user_id"])

    op.create_table(
        "chat_message_reads",
        sa.Column("read_id", sa.String(length=36), primary_key=True),
        sa.Column("message_id", sa.String(length=36), nullable=False),
        sa.Column("user_id", sa.String(length=64), nullable=False),
        sa.Column("read_at", sa.DateTime(timezone=False), nullable=False),
        sa.ForeignKeyConstraint(["message_id"], ["chat_messages.message_id"]),
        sa.UniqueConstraint("message_id", "user_id", name="uq_chat_message_read"),
    )
    op.create_index("ix_chat_message_reads_message_id", "chat_message_reads", ["message_id"])
    op.create_index("ix_chat_message_reads_user_id", "chat_message_reads", ["user_id"])

    op.create_table(
        "chat_outbox",
        sa.Column("event_id", sa.String(length=36), primary_key=True),
        sa.Column("event_type", sa.String(length=64), nullable=False),
        sa.Column("payload_json", sa.Text(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=False), nullable=False),
        sa.Column("published_at", sa.DateTime(timezone=False), nullable=True),
    )
    op.create_index("ix_chat_outbox_event_type", "chat_outbox", ["event_type"])


def downgrade() -> None:
    op.drop_table("chat_outbox")
    op.drop_table("chat_message_reads")
    op.drop_table("chat_messages")
    op.drop_table("chat_conversation_participants")
    op.drop_table("chat_conversations")

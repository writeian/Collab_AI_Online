"""add collab_setting to chat

Revision ID: add_chat_collab_setting
Revises: add_tutorial_completed_at
Create Date: 2026-11-30

Adds chat.collab_setting for the in-person / online collaboration toggle.
Values: "off" (default, today's behavior), "in_person", "online". Nullable so
existing rows need no backfill; the app reads NULL as "off".
"""
from alembic import op
import sqlalchemy as sa


revision = 'add_chat_collab_setting'
down_revision = 'add_tutorial_completed_at'
branch_labels = None
depends_on = None


def _has_column(conn) -> bool:
    if conn.dialect.name == 'sqlite':
        cols = [row[1] for row in conn.execute(sa.text("PRAGMA table_info(chat)")).fetchall()]
        return 'collab_setting' in cols
    result = conn.execute(sa.text("""
        SELECT column_name FROM information_schema.columns
        WHERE table_schema = 'public' AND table_name = 'chat' AND column_name = 'collab_setting'
    """))
    return result.fetchone() is not None


def upgrade():
    # Idempotent: the app's boot-time reconciler may already have added it.
    if not _has_column(op.get_bind()):
        op.add_column('chat', sa.Column('collab_setting', sa.String(length=16), nullable=True))


def downgrade():
    op.drop_column('chat', 'collab_setting')

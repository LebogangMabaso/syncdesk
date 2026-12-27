"""create issue_cards and sync_attempts

Revision ID: 0002
Revises: 0001
"""

import sqlalchemy as sa
from alembic import op

revision = "0002"
down_revision = "0001"
branch_labels = None
depends_on = None


def upgrade() -> None:
    op.create_table(
        "issue_cards",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("github_issue_id", sa.BigInteger(), nullable=False),
        sa.Column("trello_card_id", sa.String(64)),
        sa.Column("create_started_at", sa.DateTime(timezone=True)),
        sa.Column("last_applied_at", sa.DateTime(timezone=True)),
        sa.Column("last_applied_action", sa.String(32)),
        sa.Column("leased_until", sa.DateTime(timezone=True)),
        sa.UniqueConstraint("github_issue_id"),
        sa.UniqueConstraint("trello_card_id"),
    )
    op.create_table(
        "sync_attempts",
        sa.Column("id", sa.Integer(), primary_key=True),
        sa.Column("event_id", sa.Integer(), sa.ForeignKey("webhook_events.id"), nullable=False),
        sa.Column("number", sa.Integer(), nullable=False),
        sa.Column("started_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("finished_at", sa.DateTime(timezone=True)),
        sa.Column("outcome", sa.String(32)),
        sa.Column("http_status", sa.Integer()),
        sa.Column("error_code", sa.String(64)),
    )
    op.create_index("ix_sync_attempts_event_id", "sync_attempts", ["event_id"])


def downgrade() -> None:
    op.drop_table("sync_attempts")
    op.drop_table("issue_cards")

"""Tạo bảng feedback_message (#88).

Revision ID: 0015
Revises: 0014
Create Date: 2026-12-23 18:40:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0015"
down_revision: str | Sequence[str] | None = "0014"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "feedback_message",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("kind", sa.String(length=10), nullable=False),
        sa.Column("content", sa.Text(), nullable=False),
        sa.Column("handled_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "kind IN ('idea', 'problem', 'other')", name="feedback_message_kind_known"
        ),
    )
    op.create_index(
        "feedback_message_user_id_created_at_idx", "feedback_message", ["user_id", "created_at"]
    )


def downgrade() -> None:
    op.drop_index("feedback_message_user_id_created_at_idx", table_name="feedback_message")
    op.drop_table("feedback_message")

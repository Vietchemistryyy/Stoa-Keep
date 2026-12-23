"""Tạo bảng reflection_entry (#60).

Revision ID: 0011
Revises: 0010
Create Date: 2026-12-23 14:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0011"
down_revision: str | Sequence[str] | None = "0010"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "reflection_entry",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("entry_date", sa.Date(), nullable=False),
        sa.Column("did_well", sa.Text(), nullable=False),
        sa.Column("could_improve", sa.Text(), nullable=False),
        sa.Column("do_differently", sa.Text(), nullable=False),
        sa.Column("free_text", sa.Text(), nullable=False),
        sa.Column("mood", sa.SmallInteger(), nullable=True),
        sa.Column("version", sa.Integer(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "user_id", "entry_date", name="reflection_entry_user_id_entry_date_key"
        ),
        sa.CheckConstraint("mood BETWEEN 1 AND 5", name="reflection_entry_mood_range"),
    )


def downgrade() -> None:
    op.drop_table("reflection_entry")

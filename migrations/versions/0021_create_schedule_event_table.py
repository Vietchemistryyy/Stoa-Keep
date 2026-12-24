"""Tạo bảng schedule_event (#107).

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-24 11:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0021"
down_revision: str | Sequence[str] | None = "0020"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "schedule_event",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column("timezone", sa.String(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint(
            "(starts_at IS NOT NULL AND ends_at IS NOT NULL"
            " AND start_date IS NULL AND end_date IS NULL)"
            " OR (starts_at IS NULL AND ends_at IS NULL"
            " AND start_date IS NOT NULL AND end_date IS NOT NULL)",
            name="schedule_event_timed_or_all_day",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="schedule_event_ends_after_start"),
        sa.CheckConstraint("end_date >= start_date", name="schedule_event_end_date_after_start"),
    )
    op.create_index(
        "schedule_event_user_id_starts_at_idx", "schedule_event", ["user_id", "starts_at"]
    )
    op.create_index(
        "schedule_event_user_id_start_date_idx", "schedule_event", ["user_id", "start_date"]
    )


def downgrade() -> None:
    op.drop_index("schedule_event_user_id_start_date_idx", table_name="schedule_event")
    op.drop_index("schedule_event_user_id_starts_at_idx", table_name="schedule_event")
    op.drop_table("schedule_event")

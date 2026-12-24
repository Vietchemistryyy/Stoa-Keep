"""Thêm sự kiện lặp lại: cột quy tắc lặp và bảng schedule_event_exception (#108).

Lùi migration thì mỗi chuỗi chỉ còn lần đầu tiên.

Revision ID: 0021
Revises: 0020
Create Date: 2026-12-24 12:00:00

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
    op.add_column("schedule_event", sa.Column("recurrence_rule", sa.Text(), nullable=True))
    op.add_column("schedule_event", sa.Column("recurrence_ends_on", sa.Date(), nullable=True))
    op.create_table(
        "schedule_event_exception",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "event_id",
            BigIntegerId,
            sa.ForeignKey("schedule_event.id", ondelete="CASCADE"),
            nullable=False,
        ),
        sa.Column("original_date", sa.Date(), nullable=False),
        sa.Column("is_cancelled", sa.Boolean(), nullable=False),
        sa.Column("title", sa.String(length=200), nullable=True),
        sa.Column("starts_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("ends_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column("start_date", sa.Date(), nullable=True),
        sa.Column("end_date", sa.Date(), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.UniqueConstraint(
            "event_id", "original_date", name="schedule_event_exception_event_id_original_date_key"
        ),
        sa.CheckConstraint(
            "(is_cancelled AND title IS NULL AND starts_at IS NULL AND ends_at IS NULL"
            " AND start_date IS NULL AND end_date IS NULL)"
            " OR (NOT is_cancelled AND title IS NOT NULL"
            " AND starts_at IS NOT NULL AND ends_at IS NOT NULL"
            " AND start_date IS NULL AND end_date IS NULL)"
            " OR (NOT is_cancelled AND title IS NOT NULL"
            " AND starts_at IS NULL AND ends_at IS NULL"
            " AND start_date IS NOT NULL AND end_date IS NOT NULL)",
            name="schedule_event_exception_cancelled_or_replaced",
        ),
        sa.CheckConstraint("ends_at > starts_at", name="schedule_event_exception_ends_after_start"),
        sa.CheckConstraint(
            "end_date >= start_date", name="schedule_event_exception_end_date_after_start"
        ),
    )


def downgrade() -> None:
    op.drop_table("schedule_event_exception")
    op.drop_column("schedule_event", "recurrence_ends_on")
    op.drop_column("schedule_event", "recurrence_rule")

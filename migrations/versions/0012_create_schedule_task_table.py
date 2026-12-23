"""Tạo bảng schedule_task (#61).

Revision ID: 0012
Revises: 0011
Create Date: 2026-12-23 15:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0012"
down_revision: str | Sequence[str] | None = "0011"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.create_table(
        "schedule_task",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column(
            "user_id", BigIntegerId, sa.ForeignKey("user.id", ondelete="CASCADE"), nullable=False
        ),
        sa.Column("title", sa.String(length=200), nullable=False),
        sa.Column("note", sa.Text(), nullable=True),
        sa.Column("status", sa.String(length=10), nullable=False),
        sa.Column("due_on", sa.Date(), nullable=True),
        sa.Column("planned_for", sa.Date(), nullable=True),
        sa.Column("completed_at", sa.DateTime(timezone=True), nullable=True),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("status IN ('todo', 'done', 'cancelled')", name="schedule_task_status"),
        sa.CheckConstraint(
            "(status = 'done') = (completed_at IS NOT NULL)", name="schedule_task_completed_at"
        ),
    )
    op.create_index(
        "schedule_task_user_id_planned_for_idx", "schedule_task", ["user_id", "planned_for"]
    )
    op.create_index(
        "schedule_task_user_id_due_on_idx",
        "schedule_task",
        ["user_id", "due_on"],
        postgresql_where=sa.text("status = 'todo'"),
        sqlite_where=sa.text("status = 'todo'"),
    )


def downgrade() -> None:
    op.drop_index("schedule_task_user_id_due_on_idx", table_name="schedule_task")
    op.drop_index("schedule_task_user_id_planned_for_idx", table_name="schedule_task")
    op.drop_table("schedule_task")

"""Thêm lựa chọn của admin cho chủ đề cảnh nền, và ghi các thao tác đó vào nhật ký.

Revision ID: 0010
Revises: 0009
Create Date: 2026-12-22 20:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0010"
down_revision: str | Sequence[str] | None = "0009"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _timestamps() -> list[sa.Column]:
    return [
        sa.Column(name, sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False)
        for name in ("created_at", "updated_at")
    ]


def upgrade() -> None:
    op.create_table(
        "scene_theme_setting",
        sa.Column("theme_key", sa.String(length=30), primary_key=True),
        sa.Column("is_enabled", sa.Boolean(), nullable=False),
        sa.Column("days_before", sa.Integer(), nullable=True),
        sa.Column("days_after", sa.Integer(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("days_before BETWEEN 0 AND 60", name="scene_theme_setting_days_before"),
        sa.CheckConstraint("days_after BETWEEN 0 AND 60", name="scene_theme_setting_days_after"),
    )
    op.create_table(
        "scene_theme_choice",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("theme_key", sa.String(length=30), nullable=False),
        sa.Column("shown_until", sa.Date(), nullable=True),
        *_timestamps(),
        sa.CheckConstraint("id = 1", name="scene_theme_choice_single_row"),
    )
    with op.batch_alter_table("admin_action") as admin_action:
        admin_action.add_column(sa.Column("detail", sa.String(length=200), nullable=True))
        admin_action.drop_constraint("admin_action_action_known", type_="check")
        admin_action.create_check_constraint(
            "admin_action_action_known",
            "action IN ('reset_password', 'lock_account', 'unlock_account', 'delete_account',"
            " 'open_signup', 'close_signup', 'change_scene_theme', 'show_scene_theme',"
            " 'follow_scene_calendar')",
        )


def downgrade() -> None:
    op.execute(
        "DELETE FROM admin_action WHERE action IN"
        " ('change_scene_theme', 'show_scene_theme', 'follow_scene_calendar')"
    )
    with op.batch_alter_table("admin_action") as admin_action:
        admin_action.drop_constraint("admin_action_action_known", type_="check")
        admin_action.create_check_constraint(
            "admin_action_action_known",
            "action IN ('reset_password', 'lock_account', 'unlock_account', 'delete_account',"
            " 'open_signup', 'close_signup')",
        )
        admin_action.drop_column("detail")
    op.drop_table("scene_theme_choice")
    op.drop_table("scene_theme_setting")

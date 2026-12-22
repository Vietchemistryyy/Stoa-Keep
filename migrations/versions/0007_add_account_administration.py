"""Thêm khóa tài khoản, mật khẩu tạm, cài đặt hệ thống và nhật ký thao tác của admin (#46).

Revision ID: 0007
Revises: 0006
Create Date: 2026-12-22 09:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0007"
down_revision: str | Sequence[str] | None = "0006"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.add_column(
        "user",
        sa.Column("must_change_password", sa.Boolean(), server_default=sa.false(), nullable=False),
    )
    op.add_column("user", sa.Column("locked_at", sa.DateTime(timezone=True), nullable=True))
    op.add_column("user", sa.Column("last_active_at", sa.DateTime(timezone=True), nullable=True))
    # Lấy lần hoạt động gần nhất từ các phiên đang có, để thống kê không bắt đầu từ con số 0
    op.execute(
        'UPDATE "user" SET last_active_at = (SELECT max(last_seen_at) FROM user_session'
        ' WHERE user_session.user_id = "user".id)'
    )

    op.create_table(
        "site_settings",
        sa.Column("id", sa.Integer(), primary_key=True, autoincrement=False),
        sa.Column("allows_signup", sa.Boolean(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.CheckConstraint("id = 1", name="site_settings_single_row"),
    )

    op.create_table(
        "admin_action",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("admin_email", sa.String(length=254), nullable=False),
        sa.Column("action", sa.String(length=30), nullable=False),
        sa.Column("target_email", sa.String(length=254), nullable=True),
        sa.CheckConstraint(
            "action IN ('reset_password', 'lock_account', 'unlock_account', 'delete_account',"
            " 'open_signup', 'close_signup')",
            name="admin_action_action_known",
        ),
    )
    op.create_index("admin_action_created_at_idx", "admin_action", ["created_at"])


def downgrade() -> None:
    op.drop_index("admin_action_created_at_idx", table_name="admin_action")
    op.drop_table("admin_action")
    op.drop_table("site_settings")
    op.drop_column("user", "last_active_at")
    op.drop_column("user", "locked_at")
    op.drop_column("user", "must_change_password")

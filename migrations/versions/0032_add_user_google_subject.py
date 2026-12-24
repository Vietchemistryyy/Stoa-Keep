"""Thêm cột mã tài khoản Google đã nối (#167).

Revision ID: 0032
Revises: 0031
Create Date: 2026-12-24 18:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0032"
down_revision: str | Sequence[str] | None = "0031"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    op.add_column("user", sa.Column("google_subject", sa.String(length=255), nullable=True))
    # Index thay cho ràng buộc UNIQUE: SQLite không thêm được ràng buộc vào bảng có sẵn
    op.create_index("user_google_subject_key", "user", ["google_subject"], unique=True)


def downgrade() -> None:
    op.drop_index("user_google_subject_key", table_name="user")
    op.drop_column("user", "google_subject")

"""Thêm bảng pending_signup và cột user.email_verified_at (#111).

Revision ID: 0020
Revises: 0019
Create Date: 2026-12-24 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0020"
down_revision: str | Sequence[str] | None = "0019"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    # Tài khoản có sẵn để trống: chưa ai xác minh email đó, nhưng vẫn đăng nhập như cũ
    op.add_column("user", sa.Column("email_verified_at", sa.DateTime(timezone=True), nullable=True))
    op.create_table(
        "pending_signup",
        sa.Column("id", BigIntegerId, sa.Identity(always=True), primary_key=True),
        sa.Column("token_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("email", sa.String(length=254), nullable=False),
        sa.Column("password_hash", sa.String(), nullable=False),
        sa.Column("code_hash", sa.LargeBinary(length=32), nullable=False),
        sa.Column("code_sent_at", sa.DateTime(timezone=True), nullable=False),
        sa.Column("sent_code_count", sa.Integer(), nullable=False),
        sa.Column("wrong_code_count", sa.Integer(), nullable=False),
        sa.Column("created_at", sa.DateTime(timezone=True), nullable=False),
    )
    op.create_index("pending_signup_token_hash_key", "pending_signup", ["token_hash"], unique=True)
    op.create_index("pending_signup_email_idx", "pending_signup", ["email"])


def downgrade() -> None:
    op.drop_table("pending_signup")
    op.drop_column("user", "email_verified_at")

"""Thêm tên hiển thị và ảnh đại diện của user (#73).

Revision ID: 0013
Revises: 0012
Create Date: 2026-12-23 16:00:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0013"
down_revision: str | Sequence[str] | None = "0012"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None

BigIntegerId = sa.BigInteger().with_variant(sa.Integer(), "sqlite")


def upgrade() -> None:
    op.add_column("user", sa.Column("display_name", sa.String(length=40), nullable=True))
    op.add_column("user", sa.Column("avatar_version", sa.String(length=64), nullable=True))
    op.create_table(
        "user_avatar",
        sa.Column(
            "user_id",
            BigIntegerId,
            sa.ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        ),
        sa.Column("image", sa.LargeBinary(), nullable=False),
        sa.Column(
            "created_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
        sa.Column(
            "updated_at", sa.DateTime(timezone=True), server_default=sa.func.now(), nullable=False
        ),
    )


def downgrade() -> None:
    op.drop_table("user_avatar")
    op.drop_column("user", "avatar_version")
    op.drop_column("user", "display_name")

"""Đổi số tiền và mức tâm trạng sang cột chữ để chứa được chuỗi đã mã hóa (#290, ADR-0050).

Bản app trước (từ migration 0046) đọc và ghi được cả cột số lẫn cột chữ. Số cũ được `stoa-keep
migrate` mã hóa ở lần khởi động sau.

Bỏ hai ràng buộc CHECK vì database không so được chuỗi đã mã hóa; `EncryptedInteger` kiểm tra thay.

Revision ID: 0048
Revises: 0046
Create Date: 2026-12-29 10:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from stoa_keep.core.encryption import UNREADABLE_TEXT, EncryptedText

revision: str = "0048"
down_revision: str | Sequence[str] | None = "0046"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("expense") as batch:
        batch.drop_constraint("expense_amount_minor_positive", type_="check")
        batch.alter_column(
            "amount_minor",
            type_=sa.Text(),
            existing_type=sa.BigInteger(),
            existing_nullable=False,
            postgresql_using="amount_minor::text",
        )
    with op.batch_alter_table("reflection_entry") as batch:
        batch.drop_constraint("reflection_entry_mood_range", type_="check")
        batch.alter_column(
            "mood",
            type_=sa.Text(),
            existing_type=sa.SmallInteger(),
            postgresql_using="mood::text",
        )


def _decrypt_column(table_name: str, column_name: str) -> None:
    """Trả về số thường cho bản app cũ. Thiếu khóa thì dừng, để không ghi đè lên số thật."""
    connection = op.get_bind()
    table = sa.table(table_name, sa.column("id"), sa.column(column_name, sa.Text()))
    stored = table.c[column_name]
    rows = connection.execute(
        sa.select(table.c.id, sa.type_coerce(stored, EncryptedText())).where(
            stored.like("encrypted:v1:%")
        )
    ).all()
    for row_id, content in rows:
        if content == UNREADABLE_TEXT:
            raise RuntimeError("Cần đúng STOA_MESSAGE_ENCRYPTION_KEY để lùi migration này")
        connection.execute(
            sa.update(table).where(table.c.id == row_id).values({column_name: content})
        )


def downgrade() -> None:
    _decrypt_column("expense", "amount_minor")
    _decrypt_column("reflection_entry", "mood")
    with op.batch_alter_table("expense") as batch:
        batch.alter_column(
            "amount_minor",
            type_=sa.BigInteger(),
            existing_type=sa.Text(),
            existing_nullable=False,
            postgresql_using="amount_minor::bigint",
        )
        batch.create_check_constraint("expense_amount_minor_positive", "amount_minor > 0")
    with op.batch_alter_table("reflection_entry") as batch:
        batch.alter_column(
            "mood",
            type_=sa.SmallInteger(),
            existing_type=sa.Text(),
            postgresql_using="mood::smallint",
        )
        batch.create_check_constraint("reflection_entry_mood_range", "mood BETWEEN 1 AND 5")

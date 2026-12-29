"""Bỏ giới hạn độ dài các cột chữ riêng tư để chứa được chuỗi đã mã hóa (ADR-0050).

Chỉ nới kiểu cột, chưa đổi dữ liệu, nên bản app trước vẫn chạy được. Chữ cũ được `stoa-keep migrate`
mã hóa ở lần khởi động sau.

Tên danh mục mã hóa rồi thì mỗi lần ra một chuỗi khác, nên ràng buộc UNIQUE không còn tác dụng.

Revision ID: 0046
Revises: 0045
Create Date: 2026-12-29 09:30:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

from stoa_keep.core.encryption import UNREADABLE_TEXT, EncryptedText

revision: str = "0046"
down_revision: str | Sequence[str] | None = "0045"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    with op.batch_alter_table("expense_category") as batch:
        batch.drop_constraint("expense_category_user_id_name_key", type_="unique")
        batch.alter_column("name", type_=sa.Text(), existing_type=sa.String(50))
    for table_name in ("schedule_task", "schedule_event", "schedule_event_exception"):
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column("title", type_=sa.Text(), existing_type=sa.String(200))


def _decrypt_column(table_name: str, column_name: str) -> None:
    """Trả về chữ thường cho bản app cũ. Thiếu khóa thì dừng, để không ghi đè lên nội dung thật."""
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
    for table_name, column_name in (
        ("expense", "note"),
        ("expense_category", "name"),
        ("reflection_entry", "did_well"),
        ("reflection_entry", "could_improve"),
        ("reflection_entry", "do_differently"),
        ("reflection_entry", "free_text"),
        ("schedule_task", "title"),
        ("schedule_task", "note"),
        ("schedule_event", "title"),
        ("schedule_event_exception", "title"),
    ):
        _decrypt_column(table_name, column_name)
    for table_name in ("schedule_task", "schedule_event", "schedule_event_exception"):
        with op.batch_alter_table(table_name) as batch:
            batch.alter_column("title", type_=sa.String(200), existing_type=sa.Text())
    with op.batch_alter_table("expense_category") as batch:
        batch.alter_column("name", type_=sa.String(50), existing_type=sa.Text())
        batch.create_unique_constraint("expense_category_user_id_name_key", ["user_id", "name"])

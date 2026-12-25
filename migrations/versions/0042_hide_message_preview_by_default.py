"""Ẩn nội dung tin trong thông báo cho mọi người, ai muốn xem thì tự bật.

Đặt lại cả người đang dùng: trước đây là bật sẵn, nên không biết ai đã thật sự chọn hiện.

Revision ID: 0042
Revises: 0041
Create Date: 2026-12-25 17:45:00

"""

from collections.abc import Sequence

import sqlalchemy as sa
from alembic import op

revision: str = "0042"
down_revision: str | Sequence[str] | None = "0041"
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def _set_default_for_new_users(default: sa.True_ | sa.False_) -> None:
    """SQLite chỉ đổi được bằng cách tạo lại bảng `user`, mà xóa bảng cũ thì kéo theo dữ liệu.

    Ở đó app vẫn ghi đúng giá trị vì model tự điền khi tạo user.
    """
    if op.get_context().dialect.name == "postgresql":
        op.alter_column("user", "shows_message_preview", server_default=default)


def upgrade() -> None:
    _set_default_for_new_users(sa.false())
    user = sa.table("user", sa.column("shows_message_preview", sa.Boolean()))
    op.execute(user.update().values(shows_message_preview=False))


def downgrade() -> None:
    """Không hiện lại nội dung cho ai: lựa chọn cũ không còn, giữ kín an toàn hơn."""
    _set_default_for_new_users(sa.true())

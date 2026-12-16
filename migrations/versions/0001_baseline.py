"""baseline: điểm khởi đầu, chưa có bảng nào. Các migration sau nối tiếp từ đây.

Revision ID: 0001
Revises:
Create Date: 2026-12-16 10:28:23.461745

"""

from collections.abc import Sequence

import sqlmodel  # noqa: F401  (kiểu cột của SQLModel dùng trong migration tự sinh)

# revision identifiers, used by Alembic.
revision: str = "0001"
down_revision: str | Sequence[str] | None = None
branch_labels: str | Sequence[str] | None = None
depends_on: str | Sequence[str] | None = None


def upgrade() -> None:
    """Upgrade schema."""
    pass


def downgrade() -> None:
    """Downgrade schema."""
    pass

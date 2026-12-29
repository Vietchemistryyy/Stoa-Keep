"""Đưa database lên phiên bản bảng mà bản app đang chạy cần."""

from alembic import command
from alembic.config import Config
from alembic.runtime.migration import MigrationContext
from alembic.script import ScriptDirectory

from stoa_keep.core.db import get_engine


def is_schema_current(config: Config) -> bool:
    """Database đã đúng phiên bản bảng của bản app này, tức là không phải lần đầu bản này chạy."""
    with get_engine().connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    return current == ScriptDirectory.from_config(config).get_current_head()


def upgrade_schema(config: Config) -> bool:
    """Chạy migration tới bản mới nhất. Trả về False và không làm gì khi database mới hơn app.

    Trường hợp đó xảy ra khi rollback: image cũ không có file migration mới, `alembic upgrade` sẽ
    báo lỗi và app không khởi động được. Migration viết theo kiểu expand/contract nên app cũ vẫn
    chạy được với bảng mới (ADR-0002).
    """
    with get_engine().connect() as connection:
        current = MigrationContext.configure(connection).get_current_revision()
    known = {script.revision for script in ScriptDirectory.from_config(config).walk_revisions()}
    if current is not None and current not in known:
        return False
    command.upgrade(config, "head")
    return True

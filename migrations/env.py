"""Cấu hình Alembic: lấy URL database từ STOA_DATABASE_URL và metadata từ các model SQLModel."""

from logging.config import fileConfig

from alembic import context
from sqlmodel import SQLModel

import stoa_keep.modules
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import get_engine

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)


stoa_keep.modules.import_all_models()
target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=get_settings().database_url.get_secret_value(),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    # Dùng chung engine với app để lỗi migration cũng không chép dữ liệu người dùng vào log
    with get_engine().connect() as connection:
        # render_as_batch: cho phép ALTER TABLE trên SQLite (dùng trong test)
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        # SQLite đổi cột bằng cách tạo lại bảng. Đang kiểm tra khóa ngoại thì lúc bỏ bảng cũ, nó xóa
        # luôn các dòng trỏ tới bảng đó
        is_sqlite = connection.dialect.name == "sqlite"
        if is_sqlite:
            connection.exec_driver_sql("PRAGMA foreign_keys=OFF")
            connection.commit()
        try:
            with context.begin_transaction():
                context.run_migrations()
        finally:
            if is_sqlite:
                connection.rollback()
                connection.exec_driver_sql("PRAGMA foreign_keys=ON")


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

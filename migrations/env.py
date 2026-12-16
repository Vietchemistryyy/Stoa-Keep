"""Cấu hình Alembic: lấy URL database từ STOA_DATABASE_URL và metadata từ các model SQLModel."""

import importlib
import pkgutil
from logging.config import fileConfig

from alembic import context
from sqlalchemy import engine_from_config, pool
from sqlmodel import SQLModel

import stoa_keep.modules
from stoa_keep.core.config import get_settings

config = context.config
if config.config_file_name is not None:
    fileConfig(config.config_file_name, disable_existing_loggers=False)

config.set_main_option("sqlalchemy.url", get_settings().database_url)


def import_all_models() -> None:
    """Import `models.py` của mọi module trong stoa_keep.modules để Alembic thấy các bảng."""
    for module_info in pkgutil.iter_modules(stoa_keep.modules.__path__):
        if not module_info.ispkg:
            continue
        models_module = f"stoa_keep.modules.{module_info.name}.models"
        try:
            importlib.import_module(models_module)
        except ModuleNotFoundError as error:
            if error.name != models_module:
                raise


import_all_models()
target_metadata = SQLModel.metadata


def run_migrations_offline() -> None:
    context.configure(
        url=config.get_main_option("sqlalchemy.url"),
        target_metadata=target_metadata,
        literal_binds=True,
        dialect_opts={"paramstyle": "named"},
        render_as_batch=True,
    )
    with context.begin_transaction():
        context.run_migrations()


def run_migrations_online() -> None:
    connectable = engine_from_config(
        config.get_section(config.config_ini_section, {}),
        prefix="sqlalchemy.",
        poolclass=pool.NullPool,
    )
    with connectable.connect() as connection:
        # render_as_batch: cho phép ALTER TABLE trên SQLite (dùng trong test)
        context.configure(
            connection=connection, target_metadata=target_metadata, render_as_batch=True
        )
        with context.begin_transaction():
            context.run_migrations()


if context.is_offline_mode():
    run_migrations_offline()
else:
    run_migrations_online()

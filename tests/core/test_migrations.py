from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlmodel import SQLModel

from stoa_keep.core.db import get_engine
from stoa_keep.modules import import_all_models


def test_migrations_upgrade_and_downgrade(alembic_config, migrated_database):
    """Mọi migration phải chạy được cả chiều lên và chiều xuống (ADR-0002)."""
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")


def test_models_match_migrations(migrated_database):
    """Bảng tạo bằng migration phải khớp với model: quên viết migration là test này đỏ."""
    import_all_models()
    with get_engine().connect() as connection:
        differences = compare_metadata(MigrationContext.configure(connection), SQLModel.metadata)
    assert differences == []

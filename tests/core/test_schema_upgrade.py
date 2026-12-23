import pytest
from alembic import command
from sqlalchemy import text

from stoa_keep.core.db import get_engine
from stoa_keep.core.schema_upgrade import upgrade_schema


def _current_revision() -> str:
    with get_engine().connect() as connection:
        return connection.execute(text("SELECT version_num FROM alembic_version")).scalar_one()


def test_older_database_is_upgraded(alembic_config, migrated_database):
    newest = _current_revision()
    command.downgrade(alembic_config, "-1")
    assert upgrade_schema(alembic_config)
    assert _current_revision() == newest


def test_older_app_leaves_newer_database_untouched(alembic_config, migrated_database):
    """Rollback: database đã có migration mà image cũ không biết."""
    newest = _current_revision()
    change = text("UPDATE alembic_version SET version_num = :revision")
    with get_engine().begin() as connection:
        connection.execute(change, {"revision": "9999"})
    try:
        with pytest.raises(command.util.CommandError):
            command.upgrade(alembic_config, "head")
        assert not upgrade_schema(alembic_config)
        assert _current_revision() == "9999"
    finally:
        with get_engine().begin() as connection:
            connection.execute(change, {"revision": newest})

from alembic import command


def test_migrations_upgrade_and_downgrade(alembic_config):
    """Mọi migration phải chạy được cả chiều lên và chiều xuống (ADR-0002)."""
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "base")
    command.upgrade(alembic_config, "head")

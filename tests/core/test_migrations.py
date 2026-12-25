from alembic import command
from alembic.autogenerate import compare_metadata
from alembic.migration import MigrationContext
from sqlalchemy import text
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


def test_existing_categories_are_split_into_builtin_and_own(
    alembic_config, migrated_database, make_user, db_session
):
    """User đã ẩn "Khác" thì được hiện lại; đã đổi tên thì giữ tên cũ và có thêm "Khác" mới."""
    hidden = make_user("hidden@example.com").id
    renamed = make_user("renamed@example.com").id
    db_session.close()
    command.downgrade(alembic_config, "0007")
    with get_engine().begin() as connection:
        rename = "UPDATE expense_category SET {} WHERE name = 'Khác' AND user_id = :user_id"
        connection.execute(text(rename.format("is_archived = true")), {"user_id": hidden})
        connection.execute(text(rename.format("name = 'Linh tinh'")), {"user_id": renamed})
        connection.execute(text("UPDATE expense_category SET name = 'Xe' WHERE name = 'Đi lại'"))
    command.upgrade(alembic_config, "head")

    with get_engine().connect() as connection:
        rows = connection.execute(
            text("SELECT user_id, name, is_archived FROM expense_category WHERE is_fallback")
        ).all()
        own_names = set(
            connection.execute(
                text("SELECT name FROM expense_category WHERE NOT is_builtin")
            ).scalars()
        )
    assert sorted((row[0], row[1], bool(row[2])) for row in rows) == sorted(
        [(hidden, "Khác", False), (renamed, "Khác", False)]
    )
    assert own_names == {"Linh tinh", "Xe"}


def test_only_builtin_categories_receive_their_own_icon(
    alembic_config, migrated_database, make_user, db_session
):
    make_user()
    db_session.close()
    command.downgrade(alembic_config, "0008")
    with get_engine().begin() as connection:
        connection.execute(
            text("UPDATE expense_category SET is_builtin = false WHERE name = 'Học tập'")
        )
    command.upgrade(alembic_config, "head")
    with get_engine().connect() as connection:
        icons = dict(connection.execute(text("SELECT name, icon FROM expense_category")).all())
    assert icons["Ăn uống"] == "food"
    assert icons["Khác"] == "other"
    assert icons["Học tập"] == "tag"


def test_message_text_is_hidden_again_for_existing_users(
    alembic_config, migrated_database, make_user, db_session
):
    """Trước đây nội dung tin hiện sẵn trong thông báo, nên phải ẩn cho cả người đang dùng."""
    make_user()
    db_session.close()
    command.downgrade(alembic_config, "0041")
    with get_engine().begin() as connection:
        connection.execute(text('UPDATE "user" SET shows_message_preview = true'))
    command.upgrade(alembic_config, "head")
    with get_engine().connect() as connection:
        shown = connection.execute(text('SELECT shows_message_preview FROM "user"')).scalars().all()
    assert [bool(value) for value in shown] == [False]

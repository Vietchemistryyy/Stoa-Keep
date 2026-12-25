"""Migration 0038 gộp emoji của các nhóm thành kho chung mà tin và cảm xúc cũ vẫn đúng hình."""

import pytest
from alembic import command
from sqlalchemy import text

from stoa_keep.core.db import get_engine
from stoa_keep.modules.groups import service
from stoa_keep.modules.groups.activity import record_activity


@pytest.fixture
def lead(make_user):
    return make_user("viet@example.com")


@pytest.fixture
def group_ids(db_session, lead) -> list[int]:
    return [service.create_group(db_session, lead.id, name).id for name in ("Một", "Hai", "Ba")]


def add_group_emoji(connection, lead_id: int, group_id: int, name: str, picture: bytes) -> None:
    connection.execute(
        text(
            "INSERT INTO group_emoji (user_id, group_id, name, content, content_type, byte_size)"
            " VALUES (:user_id, :group_id, :name, :content, 'image/webp', 4)"
        ),
        {"user_id": lead_id, "group_id": group_id, "name": name, "content": picture},
    )


def test_same_name_in_two_groups_keeps_both_pictures(
    alembic_config, migrated_database, db_session, lead, group_ids
):
    first, second, third = group_ids
    # Tên có sẵn thì thả được qua service; "mèo" thì ghi thẳng sau khi lùi migration
    message_ids = {}
    for group_id in group_ids:
        message = service.send_message(db_session, lead.id, group_id, "Chào :mèo: và :cười:")
        service.toggle_reaction(db_session, lead.id, group_id, message.id, "cười")
        message_ids[group_id] = message.id
    group = service.get_group(db_session, lead.id, second)
    record_activity(db_session, group, lead.id, "emoji_added", detail="mèo")
    db_session.commit()
    lead_id = lead.id
    db_session.close()

    command.downgrade(alembic_config, "0037")
    with get_engine().begin() as connection:
        add_group_emoji(connection, lead_id, first, "mèo", b"hinh-1")
        add_group_emoji(connection, lead_id, second, "mèo", b"hinh-2")
        add_group_emoji(connection, lead_id, second, "cười", b"hinh-3")
        add_group_emoji(connection, lead_id, third, "mèo", b"hinh-1")
        add_group_emoji(connection, lead_id, third, "mèo-2", b"hinh-4")
        connection.execute(
            text(
                "INSERT INTO message_reaction (user_id, message_id, emoji_name)"
                " VALUES (:user_id, :message_id, 'mèo')"
            ),
            [{"user_id": lead_id, "message_id": message_id} for message_id in message_ids.values()],
        )
    command.upgrade(alembic_config, "head")

    pictures = {
        emoji.name: service.get_emoji(db_session, emoji.id).content
        for emoji in service.list_emoji(db_session)
        if emoji.id
    }
    assert pictures == {
        "mèo": b"hinh-1",
        "mèo-3": b"hinh-2",
        "cười-2": b"hinh-3",
        "mèo-2": b"hinh-4",
    }
    expected = {first: ["mèo", "cười"], second: ["mèo-3", "cười-2"], third: ["mèo", "cười"]}
    for group_id, names in expected.items():
        messages = service.list_changes(db_session, lead_id, group_id, 0).new_messages
        [message] = [item for item in messages if item.id == message_ids[group_id]]
        assert [part.name for part in message.body_parts if not isinstance(part, str)] == names
        assert {reaction.emoji.name for reaction in message.reactions} == set(names)
    assert messages_about_emoji(db_session, lead_id, second) == ["mèo-3"]


def messages_about_emoji(db_session, viewer_id: int, group_id: int) -> list[str]:
    """Tên emoji trong các dòng báo của nhóm."""
    messages = service.list_changes(db_session, viewer_id, group_id, 0).new_messages
    return [
        part.name
        for message in messages
        if message.is_activity
        for part in message.body_parts
        if isinstance(part, service.Emoji)
    ]


def test_downgrade_keeps_group_emoji_matching_old_messages(
    alembic_config, migrated_database, db_session, lead, group_ids
):
    """Sau khi lùi, mỗi nhóm vẫn có emoji của mình với tên đã sửa trong tin."""
    lead_id = lead.id
    db_session.close()
    command.downgrade(alembic_config, "0037")
    with get_engine().begin() as connection:
        for group_id in group_ids[:2]:
            add_group_emoji(connection, lead_id, group_id, "mèo", b"hinh-%d" % group_id)
    command.upgrade(alembic_config, "head")
    command.downgrade(alembic_config, "0037")
    try:
        with get_engine().connect() as connection:
            rows = connection.execute(text("SELECT group_id, name FROM group_emoji ORDER BY id"))
            assert [tuple(row) for row in rows] == [(group_ids[0], "mèo"), (group_ids[1], "mèo-2")]
    finally:
        command.upgrade(alembic_config, "head")

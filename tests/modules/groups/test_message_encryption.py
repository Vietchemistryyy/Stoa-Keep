"""Nội dung chat nằm trong database ở dạng đã mã hóa, và app vẫn đọc được tin cũ (ADR-0031)."""

from io import BytesIO

import pytest
from cryptography.fernet import Fernet
from PIL import Image
from sqlmodel import select, text

from stoa_keep.core.config import get_settings
from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.models import GroupImage, GroupMessage
from stoa_keep.modules.groups.pushes import new_message_pushes
from stoa_keep.modules.groups.stored_messages import encrypt_stored_messages


@pytest.fixture
def use_key(monkeypatch):
    """Đổi khóa giữa chừng: `use_key("")` là bỏ khóa."""

    def _use_key(key: str) -> None:
        monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", key)
        get_settings.cache_clear()

    return _use_key


@pytest.fixture
def user(make_user):
    return make_user("viet@example.com")


@pytest.fixture
def group_id(db_session, user) -> int:
    return service.create_group(db_session, user.id, "Nhà mình").id


def picture_file() -> bytes:
    file = BytesIO()
    Image.new("RGB", (60, 40), "red").save(file, "PNG")
    return file.getvalue()


def stored_bodies(session) -> list[str]:
    """Chữ đang thật sự nằm trong database, không qua bước giải mã."""
    return list(session.scalars(text("SELECT body FROM group_message ORDER BY id")))


def stored_images(session) -> list[bytes]:
    return [bytes(row) for row in session.scalars(text("SELECT content FROM group_image"))]


def shown_bodies(session, user, group_id) -> list[str]:
    """Đọc lại từ database, bỏ những gì session đang nhớ."""
    session.expire_all()
    page = service.read_latest_messages(session, user.id, group_id, 1000)
    return [
        message.body
        for message in page.messages
        if not message.is_activity and not message.is_deleted
    ]


def test_database_holds_neither_message_nor_image_in_the_clear(db_session, user, group_id):
    message = service.send_message(db_session, user.id, group_id, "Mã cửa là 2512", picture_file())

    assert not any("2512" in body for body in stored_bodies(db_session))
    [stored_image] = stored_images(db_session)
    assert b"WEBP" not in stored_image
    image = db_session.exec(select(GroupImage)).one()
    assert len(stored_image) < image.byte_size + 100  # không nặng thêm một phần ba như base64

    db_session.expire_all()
    assert shown_bodies(db_session, user, group_id) == ["Mã cửa là 2512"]
    content = service.get_image(db_session, user.id, group_id, image.id).content
    assert Image.open(BytesIO(content)).size == (60, 40)
    [(_, push)] = new_message_pushes(db_session, user, message)
    assert push.body.endswith("Mã cửa là 2512")


def test_details_of_activity_lines_are_encrypted_too(db_session, user, group_id):
    service.rename_group(db_session, user.id, group_id, "Hội bí mật")
    assert not any("Hội bí mật" in body for body in stored_bodies(db_session))
    [conversation] = conversations.list_conversations(db_session, user.id)
    assert conversation.last_message.body_parts == ["Bạn đã đổi tên nhóm thành Hội bí mật"]


def test_same_message_looks_different_each_time(db_session, user, group_id):
    for _ in range(2):
        service.send_message(db_session, user.id, group_id, "ok")
    first, second = stored_bodies(db_session)[-2:]
    assert first != second


def test_chat_works_without_a_key(db_session, user, group_id, use_key):
    use_key("")
    service.send_message(db_session, user.id, group_id, "Chưa có khóa", picture_file())
    assert "Chưa có khóa" in stored_bodies(db_session)
    assert shown_bodies(db_session, user, group_id) == ["Chưa có khóa"]
    assert encrypt_stored_messages(db_session) == 0
    assert "Chưa có khóa" in stored_bodies(db_session)


def test_old_messages_stay_readable_then_get_encrypted_once(db_session, user, group_id, use_key):
    key = get_settings().message_encryption_key.get_secret_value()
    use_key("")
    old = service.send_message(db_session, user.id, group_id, "Tin cũ 100%", picture_file())
    service.send_message(db_session, user.id, group_id, "", picture_file())
    deleted = service.send_message(db_session, user.id, group_id, "Tin đã xóa")
    service.delete_message(db_session, user.id, group_id, deleted.id)
    updated_at = old.updated_at
    original_images = stored_images(db_session)

    use_key(key)
    service.send_message(db_session, user.id, group_id, "Tin mới")
    assert shown_bodies(db_session, user, group_id) == ["Tin cũ 100%", "", "Tin mới"]

    assert encrypt_stored_messages(db_session) == 3  # một tin chữ, hai ảnh
    assert encrypt_stored_messages(db_session) == 0
    assert not any("Tin" in body for body in stored_bodies(db_session))
    assert not any(b"WEBP" in image for image in stored_images(db_session))
    assert shown_bodies(db_session, user, group_id) == ["Tin cũ 100%", "", "Tin mới"]
    images = db_session.exec(select(GroupImage).order_by(GroupImage.id)).all()
    assert [image.content for image in images] == original_images
    assert db_session.get(GroupMessage, old.id).updated_at == updated_at
    assert db_session.get(GroupMessage, deleted.id).body == ""


@pytest.mark.parametrize("other_key", ["", Fernet.generate_key().decode()], ids=["thiếu", "sai"])
def test_missing_or_wrong_key_hides_messages_but_keeps_the_page_working(
    db_session, user, group_id, use_key, caplog, other_key
):
    key = get_settings().message_encryption_key.get_secret_value()
    service.send_message(db_session, user.id, group_id, "Tin quan trọng", picture_file())
    image_id = db_session.exec(select(GroupImage.id)).one()

    use_key(other_key)
    assert shown_bodies(db_session, user, group_id) == ["[Không giải mã được nội dung này]"]
    assert service.get_image(db_session, user.id, group_id, image_id).content == b""
    assert "STOA_MESSAGE_ENCRYPTION_KEY" in caplog.text
    # Thả cảm xúc ghi lại dòng của tin; câu thay thế không được đè lên nội dung thật
    [message] = service.read_latest_messages(db_session, user.id, group_id, 1000).messages[-1:]
    emoji = service.list_emoji(db_session)[0]
    service.toggle_reaction(db_session, user.id, group_id, message.id, emoji.name)

    use_key(key)
    assert shown_bodies(db_session, user, group_id) == ["Tin quan trọng"]

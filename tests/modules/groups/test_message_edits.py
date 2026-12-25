"""Sửa tin của mình (ADR-0041): ai sửa được, mọi người thấy gì, nội dung cũ mất hẳn."""

from datetime import timedelta
from io import BytesIO

import pytest
from cryptography.fernet import Fernet
from PIL import Image
from sqlmodel import text

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.link_previews import PagePreview


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


def picture_file() -> bytes:
    file = BytesIO()
    Image.new("RGB", (60, 40), "red").save(file, "PNG")
    return file.getvalue()


def shown(session, viewer, group_id, message_id):
    return service.get_message_view(session, viewer.id, group_id, message_id)


def test_everyone_sees_the_new_text_and_that_it_was_edited(
    db_session, logged_in_client, viet, lan, group_id
):
    message = service.send_message(db_session, viet.id, group_id, "Hẹn 7 giờ")
    assert shown(db_session, lan, group_id, message.id).edited_at is None
    after = message.created_revision
    service.edit_message(db_session, viet.id, group_id, message.id, " Hẹn 8 giờ ")

    seen_by_lan = shown(db_session, lan, group_id, message.id)
    assert seen_by_lan.body == "Hẹn 8 giờ" and seen_by_lan.edited_at
    changes = service.list_changes(db_session, lan.id, group_id, after)
    assert [item.id for item in changes.changed_messages] == [message.id]
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert "Đã chỉnh sửa" in page and "Hẹn 7 giờ" not in page


def test_edited_text_is_encrypted_and_the_old_text_is_gone(db_session, monkeypatch, viet, group_id):
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    message = service.send_message(db_session, viet.id, group_id, "Mã cửa 1111")
    old_stored = db_session.scalar(
        text("SELECT max(body) FROM group_message WHERE activity IS NULL")
    )
    service.edit_message(db_session, viet.id, group_id, message.id, "Mã cửa 2222")
    [stored] = db_session.scalars(text("SELECT body FROM group_message WHERE activity IS NULL"))
    assert stored.startswith("encrypted:v1:") and stored != old_stored
    db_session.expire_all()
    assert shown(db_session, viet, group_id, message.id).body == "Mã cửa 2222"


def test_only_the_author_can_edit(db_session, viet, lan, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Của Việt")
    with pytest.raises(service.MessageNotFoundError):
        service.edit_message(db_session, lan.id, group_id, message.id, "Bị sửa")
    service.delete_message(db_session, viet.id, group_id, message.id)
    with pytest.raises(service.MessageNotFoundError):
        service.edit_message(db_session, viet.id, group_id, message.id, "Sống lại")


def test_same_text_is_not_an_edit(db_session, viet, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Như cũ")
    revision = message.changed_revision
    service.edit_message(db_session, viet.id, group_id, message.id, "Như cũ ")
    assert message.edited_at is None and message.changed_revision == revision


def test_text_can_be_emptied_only_when_there_is_an_image(db_session, viet, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Chỉ có chữ")
    with pytest.raises(service.MessageNotEditedError, match="để trống"):
        service.edit_message(db_session, viet.id, group_id, message.id, "  ")
    with pytest.raises(service.MessageNotEditedError, match="tối đa 2.000"):
        service.edit_message(db_session, viet.id, group_id, message.id, "a" * 2001)
    photo = service.send_message(db_session, viet.id, group_id, "Chú thích", picture_file())
    service.edit_message(db_session, viet.id, group_id, photo.id, "")
    assert shown(db_session, viet, group_id, photo.id).image


def test_mentions_follow_the_new_text(db_session, viet, lan, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Tối nay nhé")
    service.edit_message(db_session, viet.id, group_id, message.id, "Tối nay nhé @lan")
    assert shown(db_session, lan, group_id, message.id).mentions_me
    lan.display_name = "Lan Anh"
    db_session.add(lan)
    db_session.commit()
    service.edit_message(db_session, viet.id, group_id, message.id, "Mai nhé @lan")
    assert shown(db_session, lan, group_id, message.id).mentions_me  # tên cũ vẫn là nhắc người đó
    service.edit_message(db_session, viet.id, group_id, message.id, "Mai nhé")
    assert not shown(db_session, lan, group_id, message.id).mentions_me


def test_editing_a_reply_still_mentions_the_original_author(db_session, viet, lan, group_id):
    question = service.send_message(db_session, lan.id, group_id, "Mấy giờ")
    answer = service.send_message(db_session, viet.id, group_id, "7", reply_to_id=question.id)
    service.edit_message(db_session, viet.id, group_id, answer.id, "8")
    assert shown(db_session, lan, group_id, answer.id).mentions_me


def test_preview_of_a_removed_link_is_dropped(db_session, viet, group_id):
    preview = PagePreview("Trang", "Tiêu đề", "", is_video=False, image=None)
    message = service.send_message(db_session, viet.id, group_id, "https://a.vn/x")
    service.save_link_preview(db_session, viet.id, group_id, message.id, "https://a.vn/x", preview)
    assert not service.edit_message(
        db_session, viet.id, group_id, message.id, "Xem https://a.vn/x nhé"
    )
    assert shown(db_session, viet, group_id, message.id).link_preview
    assert service.edit_message(db_session, viet.id, group_id, message.id, "https://b.vn")
    assert shown(db_session, viet, group_id, message.id).link_preview is None
    with pytest.raises(service.MessageNotFoundError):  # thẻ của link cũ tới muộn
        service.save_link_preview(
            db_session, viet.id, group_id, message.id, "https://a.vn/x", preview
        )


def test_edits_are_rate_limited(db_session, viet, group_id):
    now = utc_now()
    messages = [
        service.send_message(
            db_session, viet.id, group_id, "Tin", now=now - timedelta(minutes=2 * index + 2)
        )
        for index in reversed(range(21))
    ]
    for message in messages[:20]:
        service.edit_message(db_session, viet.id, group_id, message.id, "Sửa", now)
    with pytest.raises(service.MessageNotEditedError, match="hơi nhanh"):
        service.edit_message(db_session, viet.id, group_id, messages[20].id, "Sửa", now)


def test_open_pages_get_the_new_text_quote_and_pinned_text(
    db_session, logged_in_client, viet, lan, group_id
):
    original = service.send_message(db_session, viet.id, group_id, "Bản <cũ>")
    service.send_message(db_session, lan.id, group_id, "Ừ", reply_to_id=original.id)
    service.toggle_pin(db_session, viet.id, group_id, original.id)
    after = service.get_group(db_session, viet.id, group_id).last_revision
    changes = logged_in_client.post(
        f"/groups/{group_id}/partials/messages/{original.id}/edit",
        data={"message": "Bản <mới>", "after": after},
    ).text
    assert f'id="text-{original.id}"' in changes
    assert f"innerHTML:[data-quotes='{original.id}'] .quoted-text" in changes
    assert changes.count("Bản &lt;mới&gt;") >= 4 and "cũ" not in changes
    [conversation] = conversations.list_conversations(db_session, viet.id)
    assert conversation.unread_count == 0


def test_problem_is_shown_under_the_editor(db_session, logged_in_client, viet, group_id):
    message = service.send_message(db_session, viet.id, group_id, "Chào")
    answer = logged_in_client.post(
        f"/groups/{group_id}/partials/messages/{message.id}/edit", data={"message": "", "after": 0}
    )
    assert answer.status_code == 400 and 'id="message-message"' in answer.text


def test_edit_button_is_only_on_own_messages(db_session, logged_in_client, viet, lan, group_id):
    own = service.send_message(db_session, viet.id, group_id, "Của mình")
    other = service.send_message(db_session, lan.id, group_id, "Của Lan")
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert f'data-edits="{own.id}"' in page and f'data-edits="{other.id}"' not in page
    assert f'action="/groups/{group_id}/messages/{other.id}/delete"' not in page

import re
from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import select

from stoa_keep.core.pictures import InvalidPictureError
from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.images import prepare_emoji
from stoa_keep.modules.groups.models import MessageReaction, SharedEmoji


def picture_file(size=(200, 100), file_format="PNG") -> bytes:
    file = BytesIO()
    Image.new("RGB", size).save(file, file_format)
    return file.getvalue()


@pytest.fixture
def lead(logged_in_client):
    """Trưởng nhóm, đang đăng nhập trong các test qua trang web."""
    return logged_in_client.user


@pytest.fixture
def group_id(db_session, lead) -> int:
    return service.create_group(db_session, lead.id, "Nhà mình").id


@pytest.fixture
def friend(db_session, lead, group_id, make_user):
    friend = make_user("ban@example.com")
    service.add_members(db_session, lead.id, group_id, [friend.id], None)
    return friend


def custom_emoji(db_session) -> list[service.Emoji]:
    return [emoji for emoji in service.list_emoji(db_session) if emoji.id]


# ---------- Kho emoji chung ----------


def test_emoji_picture_is_shrunk_and_heavy_gif_is_refused():
    emoji = prepare_emoji(picture_file())
    assert (emoji.content_type, emoji.width, emoji.height) == ("image/webp", 96, 48)
    with pytest.raises(InvalidPictureError, match="tối đa 256 x 256"):
        prepare_emoji(picture_file((257, 10), "GIF"))
    with pytest.raises(InvalidPictureError, match="tối đa 128 KB"):
        prepare_emoji(picture_file(file_format="GIF") + b"x" * 128 * 1024)
    with pytest.raises(InvalidPictureError, match="nặng 501 KB, tối đa 500 KB"):
        prepare_emoji(picture_file() + b"x" * 500 * 1024)


def test_anyone_can_add_emoji_and_name_is_tidied(db_session, friend):
    service.add_emoji(db_session, friend.id, " :Cười  Lăn: ", picture_file())
    [emoji] = custom_emoji(db_session)
    assert (emoji.name, emoji.added_by) == ("cười-lăn", friend.id)


@pytest.mark.parametrize(
    ("name", "content", "reason"),
    [
        ("a", picture_file(), "2 tới 30 ký tự"),
        ("a:b", picture_file(), "chỉ gồm chữ, số"),
        ("x" * 31, picture_file(), "2 tới 30 ký tự"),
        ("yêu", picture_file(), "đã có emoji tên yêu"),
        ("hỏng", b"<svg/>", "Không đọc được ảnh"),
    ],
)
def test_unsuitable_emoji_is_refused(db_session, lead, name, content, reason):
    with pytest.raises(service.EmojiNotAddedError, match=reason):
        service.add_emoji(db_session, lead.id, name, content)
    assert custom_emoji(db_session) == []


def test_name_used_by_someone_else_is_refused(db_session, lead, friend):
    service.add_emoji(db_session, lead.id, "mèo", picture_file())
    with pytest.raises(service.EmojiNotAddedError, match="đã có emoji tên mèo"):
        service.add_emoji(db_session, friend.id, "Mèo", picture_file())


def test_name_added_by_someone_else_at_the_same_moment_is_refused(db_session, lead, monkeypatch):
    service.add_emoji(db_session, lead.id, "mèo", picture_file())
    monkeypatch.setattr(service, "list_emoji", lambda session: [])
    with pytest.raises(service.EmojiNotAddedError, match="đã có emoji tên mèo"):
        service.add_emoji(db_session, lead.id, "mèo", picture_file())


def test_each_person_adds_at_most_fifty_emoji(db_session, lead, friend):
    small_picture = picture_file((2, 2))
    for number in range(50):
        service.add_emoji(db_session, lead.id, f"số-{number}", small_picture)
    with pytest.raises(service.EmojiNotAddedError, match="50 emoji"):
        service.add_emoji(db_session, lead.id, "thêm-nữa", small_picture)
    service.add_emoji(db_session, friend.id, "thêm-nữa", small_picture)


def test_emoji_counts_toward_image_storage(db_session, lead, group_id):
    service.add_emoji(db_session, lead.id, "nặng", picture_file())
    [emoji] = custom_emoji(db_session)
    service.get_emoji(db_session, emoji.id).byte_size = 30 * 1024 * 1024
    db_session.commit()
    with pytest.raises(service.EmojiNotAddedError, match="30 MB"):
        service.add_emoji(db_session, lead.id, "nữa", picture_file())
    with pytest.raises(service.MessageNotSentError, match="30 MB"):
        service.send_message(db_session, lead.id, group_id, "", picture_file())


def test_only_adder_or_admin_can_delete_emoji(db_session, lead, friend, make_user):
    service.add_emoji(db_session, friend.id, "của-bạn", picture_file())
    service.add_emoji(db_session, friend.id, "không-hợp", picture_file())
    first, second = custom_emoji(db_session)
    with pytest.raises(service.EmojiNotFoundError):
        service.delete_emoji(db_session, lead, first.id)
    service.delete_emoji(db_session, friend, first.id)
    admin = make_user("quan-tri@example.com")
    admin.is_admin = True
    service.delete_emoji(db_session, admin, second.id)
    assert custom_emoji(db_session) == []


def test_emoji_works_in_direct_chats_and_other_groups(db_session, lead, friend, make_user):
    """Người thêm và người dùng không cần ở chung cuộc trò chuyện nào."""
    service.add_emoji(db_session, lead.id, "mèo", picture_file())
    stranger = make_user("nguoi-la@example.com")
    chat_id = conversations.open_direct_chat(db_session, friend.id, stranger.id)
    other_group_id = service.create_group(db_session, stranger.id, "Nhóm riêng").id
    for place in (chat_id, other_group_id):
        message = service.send_message(db_session, stranger.id, place, "Chào :mèo:")
        view = service.toggle_reaction(db_session, stranger.id, place, message.id, "mèo")
        assert [part.name for part in view.body_parts[1:]] == ["mèo"]
        assert [reaction.emoji.name for reaction in view.reactions] == ["mèo"]
    [chat] = [
        item
        for item in conversations.list_conversations(db_session, friend.id)
        if item.id == chat_id
    ]
    assert chat.last_message.body_parts[1].id is not None


def test_deleting_emoji_removes_its_reactions_everywhere(db_session, lead, group_id):
    other_group_id = service.create_group(db_session, lead.id, "Nhóm khác").id
    service.add_emoji(db_session, lead.id, "mèo", picture_file())
    for place in (group_id, other_group_id):
        message = service.send_message(db_session, lead.id, place, "Chào :mèo:")
        service.toggle_reaction(db_session, lead.id, place, message.id, "mèo")
        service.toggle_reaction(db_session, lead.id, place, message.id, "yêu")

    [emoji] = custom_emoji(db_session)
    service.delete_emoji(db_session, lead, emoji.id)
    for place in (group_id, other_group_id):
        [*_, message] = service.list_changes(db_session, lead.id, place, 0).new_messages
        assert message.body_parts == ["Chào :mèo:"]
        assert [reaction.emoji.name for reaction in message.reactions] == ["yêu"]


def test_emoji_stays_when_its_group_or_adder_is_gone(db_session, friend, make_user):
    own_group_id = service.create_group(db_session, friend.id, "Nhóm tạm").id
    service.add_emoji(db_session, friend.id, "mèo", picture_file())
    service.remove_member(db_session, friend.id, own_group_id, friend.id)
    db_session.delete(friend)
    db_session.commit()
    [emoji] = custom_emoji(db_session)
    assert (emoji.name, emoji.added_by) == ("mèo", None)
    with pytest.raises(service.EmojiNotFoundError):
        service.delete_emoji(db_session, make_user("moi@example.com"), emoji.id)


# ---------- Emoji trong tin và cảm xúc ----------


def test_emoji_codes_in_text_become_emoji(db_session, lead, group_id):
    service.send_message(db_session, lead.id, group_id, "Hẹn 10:30:buồn: hay :lạ:?")
    [*_, message] = service.list_changes(db_session, lead.id, group_id, 0).new_messages
    before, emoji, after = message.body_parts
    assert (before, emoji.name, after) == ("Hẹn 10:30", "buồn", " hay :lạ:?")


def test_reaction_is_toggled_and_reaches_open_pages(db_session, lead, group_id, friend):
    message = service.send_message(db_session, lead.id, group_id, "Đi ăn không?")
    revision = message.created_revision
    service.toggle_reaction(db_session, friend.id, group_id, message.id, "yêu")
    view = service.toggle_reaction(db_session, lead.id, group_id, message.id, "yêu")
    assert [(item.emoji.name, len(item.people), item.is_mine) for item in view.reactions] == [
        ("yêu", 2, True)
    ]

    changes = service.list_changes(db_session, friend.id, group_id, revision)
    assert changes.new_messages == [] and changes.deleted_ids == []
    assert [changed.id for changed in changes.changed_messages] == [message.id]

    service.toggle_reaction(db_session, lead.id, group_id, message.id, "yêu")
    changes = service.list_changes(db_session, lead.id, group_id, changes.revision)
    reactions = changes.changed_messages[0].reactions
    assert [(item.people, item.is_mine) for item in reactions] == [([friend.shown_name], False)]


def test_reaction_does_not_make_a_message_unread(db_session, lead, group_id, friend):
    message = service.send_message(db_session, lead.id, group_id, "Tin")
    service.list_changes(db_session, friend.id, group_id, 0)
    service.toggle_reaction(db_session, lead.id, group_id, message.id, "haha")
    assert conversations.list_conversations(db_session, friend.id)[0].unread_count == 0


def test_deleted_message_loses_reactions_and_accepts_no_more(db_session, lead, group_id):
    message = service.send_message(db_session, lead.id, group_id, "Gửi nhầm")
    service.toggle_reaction(db_session, lead.id, group_id, message.id, "wow")
    service.delete_message(db_session, lead.id, group_id, message.id)
    assert db_session.exec(select(MessageReaction)).all() == []
    with pytest.raises(service.MessageNotFoundError):
        service.toggle_reaction(db_session, lead.id, group_id, message.id, "wow")


# ---------- Trang web ----------


def test_emoji_is_added_shown_and_deleted_through_the_pages(logged_in_client):
    url = "/groups/emoji"
    page = logged_in_client.post(url, data={"name": "mèo"}, files={"image": ("a", b"<html>")})
    assert page.status_code == 400 and "Không đọc được ảnh" in page.text
    assert 'value="mèo"' in page.text
    page = logged_in_client.post(url, data={"name": "mèo"}, files={"image": ("a", picture_file())})
    image_url = re.search(rf'src="({url}/\d+)"', page.text)[1]
    image = logged_in_client.get(image_url)
    assert image.headers["content-type"] == "image/webp"
    assert "private" in image.headers["cache-control"]
    page = logged_in_client.post(f"{image_url}/delete")
    assert page.status_code == 200 and image_url not in page.text


def test_reactions_work_with_and_without_javascript(logged_in_client, db_session, lead, group_id):
    message = service.send_message(db_session, lead.id, group_id, "<b>Chào</b> :yêu:")
    page = logged_in_client.post(
        f"/groups/{group_id}/messages/{message.id}/reactions", data={"emoji": "hoan-hô"}
    )
    assert "&lt;b&gt;Chào&lt;/b&gt; <img" in page.text
    assert 'value="hoan-hô"' in page.text and 'aria-pressed="true"' in page.text

    changes = logged_in_client.get(
        f"/groups/{group_id}/partials/changes", params={"after": message.created_revision}
    ).text
    assert re.search(rf'id="reactions-{message.id}"[^>]*hx-swap-oob="true"', changes)
    assert 'class="message-body"' not in changes

    url = f"/groups/{group_id}/partials/messages/{message.id}/reactions"
    answer = logged_in_client.post(url, data={"emoji": "hoan-hô"})
    assert "hx-swap-oob" not in answer.text and "<button" not in answer.text
    assert logged_in_client.post(url, data={"emoji": "không-có"}).status_code == 404


def test_message_box_shows_pictures_only_when_scripts_run(logged_in_client, group_id):
    """`group-editor.js` mới mở khung hiện hình; không có JavaScript thì dùng ô chữ thường."""
    page = logged_in_client.get(f"/groups/{group_id}").text
    editor = page[page.index('<div id="message-editor"') :]
    assert " hidden>" in editor[: editor.index("</div>")]
    assert '<textarea id="message" name="message"' in page
    assert 'data-writes-to="message-editor"' in page
    assert logged_in_client.get("/static/group-editor.js").status_code == 200


def test_every_builtin_emoji_has_a_drawing(logged_in_client):
    for emoji in service.BUILTIN_EMOJI:
        assert logged_in_client.get(f"/static/emoji/{emoji.drawing}.svg").status_code == 200


def test_typed_emoticons_only_become_builtin_emoji(logged_in_client, group_id):
    """`typed-emoticons.js` ghi tên emoji bằng chữ, nên đổi tên emoji thì phải sửa cả ở đó."""
    assert "/static/typed-emoticons.js" in logged_in_client.get(f"/groups/{group_id}").text
    script = logged_in_client.get("/static/typed-emoticons.js").text
    names = re.findall(r'^  \["([\w-]+)", /', script, re.MULTILINE)
    assert len(names) == 11
    assert set(names) <= {emoji.name for emoji in service.BUILTIN_EMOJI}


def test_library_keeps_its_picture_when_the_name_becomes_builtin(db_session, lead):
    db_session.add(
        SharedEmoji(
            added_by=lead.id, name="cười", content=b"anh", content_type="image/webp", byte_size=3
        )
    )
    db_session.commit()
    [smile] = [emoji for emoji in service.list_emoji(db_session) if emoji.name == "cười"]
    assert smile.id is not None


def test_direct_chat_offers_the_library(logged_in_client, db_session, lead, friend):
    service.add_emoji(db_session, friend.id, "mèo", picture_file())
    chat_id = conversations.open_direct_chat(db_session, lead.id, friend.id)
    page = logged_in_client.get(f"/groups/{chat_id}").text
    assert 'data-emoji="mèo"' in page
    assert 'href="/groups/emoji"' in page
    library = logged_in_client.get("/groups/emoji").text
    assert ":mèo:" in library and "Xóa emoji mèo" not in library

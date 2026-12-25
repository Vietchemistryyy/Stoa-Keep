"""Ảnh đại diện của nhóm: ai đổi được, ai xem được, hiện ở đâu (#203)."""

from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image
from sqlmodel import select

from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups.models import GroupAvatar

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


def picture_file(color: str | tuple[int, int, int] = "red") -> bytes:
    file = BytesIO()
    Image.new("RGB", (600, 400), color).save(file, "PNG")
    return file.getvalue()


@pytest.fixture
def lead(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, lead, lan) -> int:
    group_id = service.create_group(db_session, lead.id, "Nhà mình").id
    service.add_members(db_session, lead.id, group_id, [lan.id], None)
    return group_id


def avatar_address(session, viewer, group_id) -> str | None:
    version = conversations.list_group_avatar_versions(session, viewer.id, [group_id]).get(group_id)
    return f"/groups/{group_id}/avatar/{version}" if version else None


def last_line(session, viewer, group_id) -> str:
    message = service.read_older_messages(session, viewer.id, group_id, 10**9).messages[-1]
    return "".join(map(str, message.body_parts))


def test_any_member_sets_the_avatar_and_everyone_sees_who(db_session, lead, lan, group_id):
    service.change_group_avatar(db_session, lan.id, group_id, picture_file())

    version = conversations.list_group_avatar_versions(db_session, lead.id, [group_id])[group_id]
    image = conversations.get_group_avatar(db_session, lead.id, group_id, version)
    stored = Image.open(BytesIO(image))
    assert (stored.format, stored.size) == ("WEBP", (384, 384))
    assert last_line(db_session, lead, group_id) == "lan đã đổi ảnh nhóm"


def test_new_avatar_replaces_the_old_one_and_its_address(
    logged_in_client, db_session, lead, lan, group_id
):
    service.change_group_avatar(db_session, lead.id, group_id, picture_file("red"))
    old_address = avatar_address(db_session, lead, group_id)
    service.change_group_avatar(db_session, lan.id, group_id, picture_file("blue"))

    assert logged_in_client.get(old_address).status_code == 404
    answer = logged_in_client.get(avatar_address(db_session, lead, group_id))
    assert (answer.status_code, answer.headers["content-type"]) == (200, "image/webp")
    assert db_session.exec(select(GroupAvatar.user_id)).all() == [lan.id]


def test_saving_the_same_avatar_adds_no_line(db_session, lead, group_id):
    service.change_group_avatar(db_session, lead.id, group_id, picture_file())
    revision = service.get_group(db_session, lead.id, group_id).last_revision
    service.change_group_avatar(db_session, lead.id, group_id, picture_file())
    assert service.get_group(db_session, lead.id, group_id).last_revision == revision


def test_removing_the_avatar_brings_back_the_member_faces(
    logged_in_client, db_session, lead, group_id
):
    service.change_group_avatar(db_session, lead.id, group_id, picture_file())
    address = avatar_address(db_session, lead, group_id)
    page = logged_in_client.post(f"/groups/{group_id}/avatar", data={"remove_avatar": "true"}).text

    assert address not in page
    assert "Bạn đã gỡ ảnh nhóm" in page
    assert logged_in_client.get(address).status_code == 404


def test_changing_the_avatar_is_limited_per_minute(db_session, lead, group_id):
    for shade in range(20):
        picture = picture_file((shade * 12, 0, 0))
        service.change_group_avatar(db_session, lead.id, group_id, picture, now=NOON)
    with pytest.raises(service.InvalidGroupAvatarError, match="hơi nhanh"):
        service.change_group_avatar(db_session, lead.id, group_id, picture_file("blue"), now=NOON)
    later = NOON + timedelta(minutes=2)
    service.change_group_avatar(db_session, lead.id, group_id, picture_file("blue"), now=later)


def test_direct_chat_has_no_avatar_of_its_own(db_session, lead, lan):
    chat_id = conversations.open_direct_chat(db_session, lead.id, lan.id)
    with pytest.raises(service.GroupNotFoundError):
        service.change_group_avatar(db_session, lead.id, chat_id, picture_file())


def test_member_who_left_cannot_see_or_change_the_avatar(
    logged_in_client, db_session, lead, lan, group_id
):
    service.change_group_avatar(db_session, lan.id, group_id, picture_file())
    address = avatar_address(db_session, lan, group_id)
    service.remove_member(db_session, lead.id, group_id, lead.id)

    assert logged_in_client.get(address).status_code == 404
    with pytest.raises(service.GroupNotFoundError):
        service.change_group_avatar(db_session, lead.id, group_id, None)
    assert avatar_address(db_session, lan, group_id) == address


def test_avatar_disappears_with_the_account_that_set_it(db_session, lead, lan, group_id):
    service.change_group_avatar(db_session, lan.id, group_id, picture_file())
    db_session.delete(lan)
    db_session.commit()
    assert avatar_address(db_session, lead, group_id) is None


def test_uploaded_avatar_is_shown_wherever_the_group_is(
    logged_in_client, db_session, lead, group_id
):
    logged_in_client.post(
        f"/groups/{group_id}/avatar", files={"avatar": ("anh.png", picture_file())}
    )
    image = f'src="{avatar_address(db_session, lead, group_id)}"'
    for address in (
        "/groups",
        f"/groups/{group_id}",
        f"/groups/{group_id}/info",
        f"/groups/{group_id}/partials/window",
    ):
        assert image in logged_in_client.get(address).text, address


def test_open_chats_receive_the_new_avatar(logged_in_client, db_session, lead, lan, group_id):
    before = service.get_group(db_session, lead.id, group_id).last_revision
    service.change_group_avatar(db_session, lan.id, group_id, picture_file())
    changes = logged_in_client.get(f"/groups/{group_id}/partials/changes?after={before}").text
    assert 'id="conversation-avatar" class="conversation-avatar" hx-swap-oob="true"' in changes
    assert avatar_address(db_session, lead, group_id) in changes


@pytest.mark.parametrize(
    ("files", "explanation"),
    [
        (None, "Bạn chưa chọn ảnh"),
        ({"avatar": ("anh.png", b"khong phai anh")}, "Không đọc được ảnh này"),
    ],
)
def test_form_explains_why_the_avatar_was_not_saved(logged_in_client, group_id, files, explanation):
    answer = logged_in_client.post(f"/groups/{group_id}/avatar", files=files)
    assert answer.status_code == 400
    assert explanation in answer.text


def test_group_avatar_opens_large_from_the_info_panel(
    logged_in_client, db_session, lead, lan, group_id
):
    opening = 'data-opens-photo="Ảnh nhóm Nhà mình" aria-label="Xem ảnh nhóm"'
    for address in (f"/groups/{group_id}", f"/groups/{group_id}/info"):
        assert opening not in logged_in_client.get(address).text, address

    service.change_group_avatar(db_session, lan.id, group_id, picture_file())
    link = f'<a href="{avatar_address(db_session, lead, group_id)}" {opening}'
    for address in (f"/groups/{group_id}", f"/groups/{group_id}/info"):
        assert link in logged_in_client.get(address).text, address

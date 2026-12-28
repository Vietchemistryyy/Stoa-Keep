from datetime import UTC, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.modules.groups import conversations, service

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


@pytest.fixture
def newcomer(make_user):
    return make_user("nguoi-moi@example.com")


@pytest.fixture
def group_id(db_session, logged_in_client) -> int:
    """Nhóm có một tin cũ 10 ngày kèm ảnh và một tin cũ 1 ngày."""
    lead = logged_in_client.user
    group_id = service.create_group(db_session, lead.id, "Nhà mình").id
    picture = BytesIO()
    Image.new("RGB", (60, 40)).save(picture, "PNG")
    for body, days_ago in [("Tin mười ngày trước", 10), ("Tin hôm qua", 1)]:
        service.send_message(
            db_session,
            lead.id,
            group_id,
            body,
            picture.getvalue(),
            now=NOON - timedelta(days=days_ago),
        )
    return group_id


def bodies(session, user, group_id):
    return [
        message.body
        for message in service.read_older_messages(session, user.id, group_id, 10**9).messages
        if not message.is_activity
    ]


@pytest.mark.parametrize(
    ("shared_days", "expected"),
    [(0, []), (7, ["Tin hôm qua"]), (None, ["Tin mười ngày trước", "Tin hôm qua"])],
)
def test_newcomer_reads_only_the_shared_history(
    db_session, logged_in_client, group_id, newcomer, shared_days, expected
):
    lead = logged_in_client.user
    service.add_members(db_session, lead.id, group_id, [newcomer.id], shared_days, now=NOON)
    assert bodies(db_session, newcomer, group_id) == expected
    # Tin cũ được chia sẻ không tính là chưa đọc, chỉ có dòng báo mình vừa được thêm
    assert conversations.list_conversations(db_session, newcomer.id)[0].unread_count == 1
    [notification] = conversations.unread_notifications(db_session, newcomer)
    assert (notification.detail, notification.count) == ("Bạn vừa được thêm vào nhóm", 1)
    service.send_message(db_session, lead.id, group_id, "Chào bạn mới")
    assert bodies(db_session, newcomer, group_id) == [*expected, "Chào bạn mới"]


def test_unshared_message_is_unreachable_in_every_way(
    db_session, logged_in_client, group_id, newcomer
):
    lead = logged_in_client.user
    old = service.read_older_messages(db_session, lead.id, group_id, 10**9).messages[1]
    service.add_members(db_session, lead.id, group_id, [newcomer.id], 0)

    # Cảm xúc làm tin cũ "vừa thay đổi", tin bị xóa cũng vậy: người mới vẫn không được biết
    service.toggle_reaction(db_session, lead.id, group_id, old.id, "yêu")
    changes = service.list_changes(db_session, newcomer.id, group_id, 0)
    assert [message.body_parts for message in changes.new_messages] == [
        [f"{lead.shown_name} đã thêm bạn, không chia sẻ tin cũ"]
    ]
    assert changes.changed_messages == []
    for action in [
        lambda: service.toggle_reaction(db_session, newcomer.id, group_id, old.id, "yêu"),
        lambda: service.get_image(db_session, newcomer.id, group_id, old.image.id),
    ]:
        with pytest.raises(service.MessageNotFoundError):
            action()
    service.delete_message(db_session, lead.id, group_id, old.id)
    changes = service.list_changes(db_session, newcomer.id, group_id, 0)
    assert changes and changes.changed_messages == []


def test_nobody_is_added_when_one_of_them_cannot_be(
    db_session, logged_in_client, group_id, newcomer, make_user
):
    busy = make_user("ban-ron@example.com")
    for number in range(20):
        service.create_group(db_session, busy.id, f"Nhóm {number}")
    page = logged_in_client.post(
        f"/groups/{group_id}/members", data={"chosen": [newcomer.id, busy.id]}
    )
    assert page.status_code == 400 and "ban-ron đang ở trong quá nhiều nhóm" in page.text
    assert len(service.list_members(db_session, logged_in_client.user.id, group_id)) == 1


def test_lead_finds_and_adds_people_by_name(logged_in_client, group_id, newcomer, make_user):
    other = make_user("lan@example.com")
    found = logged_in_client.get(
        f"/groups/{group_id}/partials/people", params={"person": "nguoi", "chosen": other.id}
    ).text
    assert "nguoi***@example.com" in found and newcomer.email not in found
    assert f'value="{other.id}" checked' in found
    assert f'value="{newcomer.id}">' in found

    url = f"/groups/{group_id}/members"
    without_javascript = logged_in_client.post(url, data={"person": "nguoi"})
    assert "Hãy chọn người trong danh sách gợi ý" in without_javascript.text
    assert f'name="chosen" value="{newcomer.id}"' in without_javascript.text

    page = logged_in_client.post(url, data={"chosen": [other.id, newcomer.id], "history": "all"})
    assert page.status_code == 200 and "3 người" in page.text


@pytest.mark.parametrize("days", [-1, 366])
def test_number_of_shared_days_is_limited(logged_in_client, group_id, newcomer, days):
    page = logged_in_client.post(
        f"/groups/{group_id}/members",
        data={"chosen": [newcomer.id], "history": "recent", "days": days},
    )
    assert page.status_code == 400 and "phải từ 1 tới 365" in page.text


def test_only_the_lead_can_search_for_people(db_session, logged_in_client, make_user):
    friend = make_user("ban@example.com")
    group_id = service.create_group(db_session, friend.id, "Nhóm của bạn").id
    service.add_members(db_session, friend.id, group_id, [logged_in_client.user.id], 0)
    url = f"/groups/{group_id}/partials/people"
    assert logged_in_client.get(url, params={"person": "ban"}).status_code == 403

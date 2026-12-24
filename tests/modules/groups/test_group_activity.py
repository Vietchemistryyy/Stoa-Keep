from datetime import UTC, date, datetime, timedelta
from io import BytesIO

import pytest
from PIL import Image

from stoa_keep.core.money import Money
from stoa_keep.modules.groups import conversations, expense_service, service
from stoa_keep.modules.groups.expense_service import SharedExpenseDraft

NOON = datetime(2026, 12, 23, 5, tzinfo=UTC)


@pytest.fixture
def lead(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def minh(make_user):
    return make_user("minh@example.com")


@pytest.fixture
def group_id(db_session, lead, lan) -> int:
    group_id = service.create_group(db_session, lead.id, "Nhà mình").id
    service.add_members(db_session, lead.id, group_id, [lan.id], None)
    return group_id


def activity_lines(session, viewer, group_id):
    page = service.read_older_messages(session, viewer.id, group_id, 10**9)
    return [message for message in page.messages if message.is_activity]


def sentences(session, viewer, group_id):
    return [
        "".join(map(str, line.body_parts)) for line in activity_lines(session, viewer, group_id)
    ]


def test_lines_are_written_from_the_viewers_side(db_session, lead, lan, group_id):
    assert sentences(db_session, lead, group_id) == [
        "Bạn đã tạo nhóm",
        "Bạn đã thêm lan và chia sẻ toàn bộ tin cũ",
    ]
    assert sentences(db_session, lan, group_id) == [
        f"{lead.shown_name} đã tạo nhóm",
        f"{lead.shown_name} đã thêm bạn và chia sẻ toàn bộ tin cũ",
    ]


@pytest.mark.parametrize(
    ("shared_days", "ending"),
    [(0, ", không chia sẻ tin cũ"), (7, " và chia sẻ tin 7 ngày gần đây")],
)
def test_adding_several_people_is_one_line_with_the_shared_history(
    db_session, lead, minh, make_user, group_id, shared_days, ending
):
    hoa = make_user("hoa@example.com")
    service.add_members(db_session, lead.id, group_id, [minh.id, hoa.id], shared_days)
    assert sentences(db_session, lead, group_id)[-1] == f"Bạn đã thêm minh và hoa{ending}"


def test_leaving_names_the_new_lead_and_removing_names_the_person(
    db_session, lead, lan, minh, group_id
):
    service.add_members(db_session, lead.id, group_id, [minh.id], None)
    service.remove_member(db_session, lead.id, group_id, minh.id)
    assert sentences(db_session, lan, group_id)[-1] == (
        f"{lead.shown_name} đã mời minh ra khỏi nhóm"
    )
    service.remove_member(db_session, lead.id, group_id, lead.id)
    assert sentences(db_session, lan, group_id)[-1] == (
        f"{lead.shown_name} đã rời nhóm. Trưởng nhóm mới là bạn"
    )


def test_pin_line_links_to_the_message_until_it_is_deleted(
    db_session, logged_in_client, lead, group_id
):
    message = service.send_message(db_session, lead.id, group_id, "Mật khẩu wifi")
    changes = logged_in_client.post(
        f"/groups/{group_id}/partials/messages/{message.id}/pin",
        data={"after": message.created_revision},
    ).text
    assert "đã ghim một tin" in changes
    assert f'data-shows-message="message-{message.id}"' in changes

    db_session.expire_all()  # trang web vừa ghim bằng session khác
    service.toggle_pin(db_session, lead.id, group_id, message.id)
    service.delete_message(db_session, lead.id, group_id, message.id)
    lines = activity_lines(db_session, lead, group_id)
    assert lines[-1].body_parts == ["Bạn đã bỏ ghim một tin"]
    assert all(line.about_message_id is None for line in lines)


def test_newcomer_cannot_trace_unshared_messages_through_lines(
    db_session, lead, lan, minh, group_id
):
    old = service.send_message(db_session, lead.id, group_id, "Chuyện cũ")
    service.toggle_pin(db_session, lead.id, group_id, old.id)
    service.add_members(db_session, lead.id, group_id, [minh.id], 0)
    service.toggle_pin(db_session, lan.id, group_id, old.id)
    assert sentences(db_session, minh, group_id) == [
        f"{lead.shown_name} đã thêm bạn, không chia sẻ tin cũ",
        "lan đã bỏ ghim một tin",
    ]
    assert activity_lines(db_session, minh, group_id)[-1].about_message_id is None


def test_shared_expenses_and_settlements_are_announced(db_session, lead, lan, group_id):
    draft = SharedExpenseDraft(
        Money(100_000, "VND"),
        "Ăn lẩu",
        lead.id,
        frozenset({lead.id, lan.id}),
        date(2026, 12, 1),
    )
    expense = expense_service.record_expense(db_session, lead, group_id, draft)
    expense_service.settle(db_session, lan, group_id, lan.id, lead.id, Money(50_000, "VND"))
    expense_service.delete_expense(db_session, lead.id, group_id, expense.id)
    assert sentences(db_session, lead, group_id)[2:] == [
        "Bạn đã ghi khoản chi Ăn lẩu, 100.000 ₫",
        "lan đã trả bạn 50.000 ₫",
        "Bạn đã xóa khoản chi Ăn lẩu, 100.000 ₫",
    ]


def test_adding_and_deleting_an_emoji_is_announced(db_session, lead, group_id):
    picture = BytesIO()
    Image.new("RGB", (32, 32), "red").save(picture, "PNG")
    service.add_emoji(db_session, lead.id, group_id, "mèo", picture.getvalue())
    emoji = service.list_emoji(db_session, lead.id, group_id)[-1]
    assert activity_lines(db_session, lead, group_id)[-1].body_parts == [
        "Bạn đã thêm emoji ",
        emoji,
        " cho nhóm",
    ]
    service.delete_emoji(db_session, lead.id, group_id, emoji.id)
    assert sentences(db_session, lead, group_id)[-1] == "Bạn đã xóa emoji mèo của nhóm"


def test_lines_are_not_unread_for_people_who_were_already_there(
    db_session, lead, lan, minh, group_id
):
    revision = service.get_group(db_session, lan.id, group_id).last_revision
    service.read_latest_messages(db_session, lan.id, group_id, revision)
    message = service.send_message(db_session, lan.id, group_id, "Hẹn 7 giờ")
    service.toggle_pin(db_session, lead.id, group_id, message.id)
    service.add_members(db_session, lead.id, group_id, [minh.id], None)
    [conversation] = conversations.list_conversations(db_session, lan.id)
    assert conversation.unread_count == 0
    assert conversation.last_message.is_activity
    assert conversations.unread_notifications(db_session, lan) == []


def test_lines_cannot_be_deleted_pinned_or_reacted_to(db_session, lead, group_id):
    line = activity_lines(db_session, lead, group_id)[0]
    for action in [
        lambda: service.delete_message(db_session, lead.id, group_id, line.id),
        lambda: service.toggle_pin(db_session, lead.id, group_id, line.id),
        lambda: service.toggle_reaction(db_session, lead.id, group_id, line.id, "yêu"),
    ]:
        with pytest.raises(service.MessageNotFoundError):
            action()


def test_name_disappears_from_lines_with_the_account(db_session, lead, minh, group_id):
    service.add_members(db_session, lead.id, group_id, [minh.id], 0)
    db_session.delete(minh)
    db_session.commit()
    assert sentences(db_session, lead, group_id)[-1] == (
        "Bạn đã thêm một tài khoản đã xóa, không chia sẻ tin cũ"
    )


def test_pinning_too_fast_is_refused(db_session, lead, group_id):
    message = service.send_message(db_session, lead.id, group_id, "Tin", now=NOON)
    for _ in range(19):
        service.toggle_pin(db_session, lead.id, group_id, message.id, now=NOON)
    with pytest.raises(service.MessageNotPinnedError):
        service.toggle_pin(db_session, lead.id, group_id, message.id, now=NOON)
    later = NOON + timedelta(minutes=2)
    service.toggle_pin(db_session, lead.id, group_id, message.id, now=later)

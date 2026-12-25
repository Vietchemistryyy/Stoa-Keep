import re
from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.core.clock import utc_now
from stoa_keep.core.money import Money
from stoa_keep.modules.groups import (
    conversations,
    debts,
    expense_router,
    expense_service,
    router,
    service,
)
from stoa_keep.modules.groups.conversations import MuteStatus
from stoa_keep.modules.groups.pushes import (
    added_to_group_push,
    expense_pushes,
    new_message_pushes,
)


@pytest.fixture
def binh(make_user):
    return make_user("binh@example.com")


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, binh, lan) -> int:
    group_id = service.create_group(db_session, binh.id, "Nhà mình").id
    service.add_members(db_session, binh.id, group_id, [lan.id], shared_days=None)
    return group_id


def test_group_message_tells_everyone_but_the_sender(db_session, binh, lan, group_id):
    message = service.send_message(db_session, binh.id, group_id, "Tối nay\năn gì?")
    [(recipient_ids, push)] = new_message_pushes(db_session, binh, message)
    assert recipient_ids == [lan.id]
    assert (push.key, push.title, push.body, push.path) == (
        f"group-{group_id}",
        "Nhà mình",
        "binh: Tối nay ăn gì?",
        f"/groups/{group_id}",
    )


def test_direct_message_is_titled_with_the_sender_and_long_text_is_cut(db_session, binh, lan):
    chat_id = conversations.open_direct_chat(db_session, binh.id, lan.id)
    message = service.send_message(db_session, binh.id, chat_id, "a" * 2000)
    [(recipient_ids, push)] = new_message_pushes(db_session, binh, message)
    assert (recipient_ids, push.title, len(push.body)) == ([lan.id], "binh", 140)


@pytest.mark.parametrize("path", ["messages", "partials/changes"])
def test_sending_from_the_page_pushes_to_the_others(
    db_session, logged_in_client, lan, monkeypatch, path
):
    pushes = []
    monkeypatch.setattr(router, "send_push", lambda *arguments: pushes.append(arguments))
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    service.add_members(db_session, logged_in_client.user.id, group_id, [lan.id], shared_days=None)
    address = f"/groups/{group_id}/{path}"
    logged_in_client.post(address, data={"message": "", "after": 0})
    assert pushes == []  # tin lỗi thì không báo ai
    logged_in_client.post(address, data={"message": "Chào", "after": 0})
    [(recipient_ids, push)] = pushes
    assert (recipient_ids, push.body) == ([lan.id], "viet: Chào")


def test_muted_conversation_stays_quiet_but_still_counts(db_session, binh, lan, group_id):
    conversations.mute(db_session, lan, group_id, "forever")
    service.list_changes(db_session, lan.id, group_id, 0)  # đã đọc dòng báo được thêm vào nhóm
    message = service.send_message(db_session, binh.id, group_id, "Chào")
    assert new_message_pushes(db_session, binh, message)[0][0] == []
    assert [item.count for item in conversations.unread_notifications(db_session, lan)] == [1]
    assert not conversations.mute_status(db_session, binh, group_id).is_muted
    conversations.mute(db_session, lan, group_id, "none")
    assert new_message_pushes(db_session, binh, message)[0][0] == [lan.id]


def test_mentioned_person_is_told_separately_even_when_muted(
    db_session, make_user, binh, lan, group_id
):
    minh = make_user("minh@example.com")
    service.add_members(db_session, binh.id, group_id, [minh.id], None)
    conversations.mute(db_session, lan, group_id, "hour")
    message = service.send_message(db_session, binh.id, group_id, "@lan đặt bàn nhé")

    [(mentioned_ids, mention), (other_ids, push)] = new_message_pushes(db_session, binh, message)
    assert (mentioned_ids, mention.body) == ([lan.id], "binh nhắc tới bạn: @lan đặt bàn nhé")
    assert mention.discreet_body == "binh nhắc tới bạn"
    assert (other_ids, push.body) == ([minh.id], "binh: @lan đặt bàn nhé")
    assert push.discreet_body == "binh vừa nhắn tin"
    assert mention.key == push.key


def test_expense_tells_each_person_their_own_share(db_session, make_user, binh, lan, group_id):
    outsider = make_user("minh@example.com")
    service.add_members(db_session, binh.id, group_id, [outsider.id], None)
    draft = expense_service.SharedExpenseDraft(
        Money(300_000, "VND"), "Ăn tối", binh.id, frozenset({binh.id, lan.id})
    )
    expense = expense_service.record_expense(db_session, binh, group_id, draft)
    [(recipient_ids, push)] = expense_pushes(db_session, binh, expense)
    assert recipient_ids == [lan.id]
    assert push.body == "Ăn tối: binh trả 300.000 ₫, phần của bạn 150.000 ₫"

    # Ghi hộ: người trả tiền cũng được biết
    expense = expense_service.record_expense(db_session, lan, group_id, draft)
    [(recipient_ids, push)] = expense_pushes(db_session, lan, expense)
    assert (recipient_ids, push.body) == ([binh.id], "lan ghi khoản bạn trả: Ăn tối, 300.000 ₫")


@pytest.mark.parametrize(
    ("actor_name", "body"),
    [("lan", "lan đã trả bạn 150.000 ₫"), ("binh", "binh đã nhận 150.000 ₫ bạn trả")],
)
def test_settlement_tells_the_other_side(db_session, binh, lan, group_id, actor_name, body):
    draft = expense_service.SharedExpenseDraft(
        Money(300_000, "VND"), "Ăn tối", binh.id, frozenset({binh.id, lan.id})
    )
    expense_service.record_expense(db_session, binh, group_id, draft)
    actor, other = (lan, binh) if actor_name == "lan" else (binh, lan)
    settlement = debts.settle(db_session, actor, group_id, lan.id, binh.id, Money(150_000, "VND"))
    [(recipient_ids, push)] = expense_pushes(db_session, actor, settlement)
    assert (recipient_ids, push.body) == ([other.id], body)


@pytest.mark.parametrize("headers", [{}, {"HX-Request": "true"}])
def test_expenses_and_settlements_push_from_the_page_and_the_conversation(
    db_session, logged_in_client, lan, monkeypatch, headers
):
    pushes = []
    monkeypatch.setattr(expense_router, "send_push", lambda *arguments: pushes.append(arguments))
    viet = logged_in_client.user
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], shared_days=None)
    expense = {"description": "Ăn tối", "payer": viet.id, "participants": [viet.id, lan.id]}
    address = f"/groups/{group_id}/"
    logged_in_client.post(f"{address}expenses", data=expense | {"amount": "nhiều"}, headers=headers)
    assert pushes == []  # khoản lỗi thì không báo ai
    logged_in_client.post(f"{address}expenses", data=expense | {"amount": "100k"}, headers=headers)
    debt = {"payer": lan.id, "receiver": viet.id, "amount_minor": 50_000}
    logged_in_client.post(f"{address}settlements", data=debt, headers=headers)
    assert [(recipient_ids, push.body) for recipient_ids, push in pushes] == [
        ([lan.id], "Ăn tối: viet trả 100.000 ₫, phần của bạn 50.000 ₫"),
        ([lan.id], "viet đã nhận 50.000 ₫ bạn trả"),
    ]


def test_new_member_is_told_who_added_them(db_session, logged_in_client, lan, monkeypatch):
    pushes = []
    monkeypatch.setattr(router, "send_push", lambda *arguments: pushes.append(arguments))
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    logged_in_client.post(f"/groups/{group_id}/members", data={"chosen": lan.id})
    expected = added_to_group_push(db_session, logged_in_client.user, group_id)
    assert pushes == [([lan.id], expected)]
    assert expected.body == "viet vừa thêm bạn vào nhóm"


def test_timed_mute_ends_by_itself(db_session, binh, lan, group_id):
    message = service.send_message(db_session, binh.id, group_id, "Chào")
    conversations.mute(db_session, lan, group_id, "eight_hours")
    assert new_message_pushes(db_session, binh, message)[0][0] == []

    conversations.mute(db_session, lan, group_id, "hour", now=utc_now() - timedelta(minutes=61))
    assert not conversations.mute_status(db_session, lan, group_id).is_muted
    assert new_message_pushes(db_session, binh, message)[0][0] == [lan.id]


def test_choosing_again_replaces_the_previous_choice(db_session, lan, group_id):
    now = datetime(2026, 12, 25, 7, tzinfo=UTC)
    conversations.mute(db_session, lan, group_id, "forever")
    assert conversations.mute_status(db_session, lan, group_id) == MuteStatus(True, None)
    conversations.mute(db_session, lan, group_id, "hour", now=now)
    status = conversations.mute_status(db_session, lan, group_id, now=now)
    assert (status.until.hour, status.until.minute) == (15, 0)  # giờ Việt Nam
    conversations.mute(db_session, lan, group_id, "none", now=now)
    assert not conversations.mute_status(db_session, lan, group_id, now=now).is_muted


def test_mute_button_offers_durations_and_turns_back_on_in_one_press(db_session, logged_in_client):
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    choices = logged_in_client.get(f"/groups/{group_id}/partials/mute-choices").text
    assert re.findall(r'name="duration" value="(\w+)"', choices) == [
        "quarter_hour",
        "hour",
        "eight_hours",
        "day",
        "forever",
    ]
    address = f"/groups/{group_id}/partials/mute"
    button = logged_in_client.post(address, data={"duration": "hour"}).text
    assert 'aria-pressed="true"' in button
    assert re.search(r"Tắt tới \d\d:\d\d<", button)
    assert 'name="duration" value="none"' in button
    assert 'aria-pressed="false"' in logged_in_client.post(address, data={"duration": "none"}).text
    assert logged_in_client.post(address, data={"duration": "year"}).status_code == 422


def test_mute_button_works_without_javascript(db_session, logged_in_client):
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà mình").id
    page = logged_in_client.post(f"/groups/{group_id}/mute", data={"duration": "forever"}).text
    assert "Đang tắt thông báo tới khi bạn bật lại" in page
    logged_in_client.post(f"/groups/{group_id}/mute", data={"duration": "none"})
    assert not conversations.mute_status(db_session, logged_in_client.user, group_id).is_muted

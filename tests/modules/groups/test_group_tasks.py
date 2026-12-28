"""Màn chi tiêu nhóm: nhắc người nợ, bữa sau tới lượt ai, số của tháng, tạo lại hóa đơn cũ."""

from datetime import UTC, date, datetime, timedelta

import pytest

from stoa_keep.core.bank_accounts import save_bank_account
from stoa_keep.core.money import Money
from stoa_keep.modules.groups import debts, expense_router, reminders, service, summary
from stoa_keep.modules.groups import expense_service as expenses
from stoa_keep.modules.groups.pushes import reminder_pushes

NOW = datetime(2026, 12, 28, 5, 0, tzinfo=UTC)


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def minh(make_user):
    return make_user("minh@example.com")


@pytest.fixture
def viet(logged_in_client):
    return logged_in_client.user


@pytest.fixture
def group_id(db_session, viet, lan, minh):
    group_id = service.create_group(db_session, viet.id, "Hội ăn trưa").id
    service.add_members(db_session, viet.id, group_id, [lan.id, minh.id], None)
    return group_id


def record(db_session, payer, group_id, people, amount=90_000, description="Cơm trưa", day=None):
    draft = expenses.SharedExpenseDraft(
        Money(amount, "VND"), description, frozenset(person.id for person in people), day
    )
    return expenses.record_expense(db_session, payer, group_id, draft)


def owed_to(db_session, user, group_id):
    return debts.list_debts(db_session, user.id, group_id)


# ---------- Nhắc ----------


def test_each_debtor_is_reminded_of_their_own_amount_at_most_once_a_day(
    db_session, viet, group_id, lan, minh
):
    record(db_session, viet, group_id, [viet, lan, minh])
    record(db_session, lan, group_id, [viet, lan], 20_000)
    reminded = reminders.remind_debtors(db_session, viet, group_id, NOW)
    pushes = reminder_pushes(db_session, viet, group_id, reminded)
    assert {ids[0]: push.body for ids, push in pushes} == {
        lan.id: f"{viet.shown_name} nhắc bạn trả lại 20.000 ₫",
        minh.id: f"{viet.shown_name} nhắc bạn trả lại 30.000 ₫",
    }
    assert reminders.remind_debtors(db_session, viet, group_id, NOW + timedelta(hours=23)) == []
    assert len(reminders.remind_debtors(db_session, viet, group_id, NOW + timedelta(days=1))) == 2


def test_nobody_is_reminded_when_nobody_owes(db_session, viet, group_id, lan):
    record(db_session, lan, group_id, [viet, lan])
    assert reminders.remind_debtors(db_session, viet, group_id, NOW) == []
    assert reminders.can_remind(db_session, viet.id, group_id, NOW)  # không mất lượt nhắc


def test_debtor_sees_the_reminder_until_it_is_old_or_about_earlier_bills(
    db_session, viet, group_id, lan, minh
):
    record(db_session, viet, group_id, [viet, lan])
    moment = owed_to(db_session, lan, group_id)[0].own_shares[0].recorded_at
    reminders.remind_debtors(db_session, viet, group_id, moment + timedelta(minutes=1))
    owed = owed_to(db_session, lan, group_id)
    soon, late = moment + timedelta(days=1), moment + timedelta(days=4)
    assert reminders.list_reminders(db_session, group_id, owed, soon) == {viet.id}
    assert reminders.list_reminders(db_session, group_id, owed, late) == set()
    # Minh chỉ nợ sau lời nhắc nên không bị coi là đã nhắc
    bill = record(db_session, viet, group_id, [viet, minh])
    bill.created_at = moment + timedelta(hours=1)
    db_session.commit()
    owed = owed_to(db_session, minh, group_id)
    assert reminders.list_reminders(db_session, group_id, owed, soon) == set()


def test_reminding_from_the_page_pushes_and_says_it_is_done(
    db_session, logged_in_client, viet, group_id, lan, monkeypatch
):
    pushes = []
    monkeypatch.setattr(expense_router, "send_push", lambda *arguments: pushes.append(arguments))
    record(db_session, viet, group_id, [viet, lan])
    address = f"/groups/{group_id}/reminders"
    response = logged_in_client.post(address, headers={"HX-Request": "true"})
    assert response.headers["HX-Trigger"] == "expense-recorded, expenses-changed"
    assert [ids for ids, _ in pushes] == [[lan.id]]
    assert "Đã nhắc" in logged_in_client.post(address).text
    assert len(pushes) == 1


# ---------- Số chung của nhóm ----------


def test_next_payer_is_who_paid_least_for_their_share(db_session, viet, group_id, lan, minh):
    today = date(2026, 12, 28)
    assert summary.get_group_summary(db_session, viet.id, group_id, today).next_payer is None
    record(db_session, viet, group_id, [viet, lan, minh], 90_000)
    record(db_session, lan, group_id, [lan, minh], 40_000)
    next_payer = summary.get_group_summary(db_session, viet.id, group_id, today).next_payer
    assert next_payer.member.user_id == minh.id
    assert (next_payer.paid, next_payer.own_share) == (Money(0, "VND"), Money(50_000, "VND"))


def test_month_total_leaves_out_other_months_and_settlements(db_session, viet, group_id, lan):
    record(db_session, viet, group_id, [viet, lan], 50_000, day=date(2026, 1, 31))
    record(db_session, viet, group_id, [viet, lan], 70_000, day=date(2026, 2, 1))
    debts.settle(db_session, lan, group_id, lan.id, viet.id, Money(60_000, "VND"))
    result = summary.get_group_summary(db_session, viet.id, group_id, date(2026, 2, 10))
    assert (result.month_total, result.month_bill_count) == (Money(70_000, "VND"), 1)


def test_recent_names_are_unique_and_short(db_session, viet, group_id):
    for name in ["Cà phê", "Cơm trưa", "cơm trưa", "Một cái tên dài quá để đặt lên nút bấm"]:
        record(db_session, viet, group_id, [viet], description=name)
    assert summary.list_recent_names(db_session, viet.id, group_id) == ["cơm trưa", "Cà phê"]


# ---------- Trên trang ----------


def test_each_debt_is_one_row_and_its_button_opens_the_qr_code(
    db_session, logged_in_client, viet, group_id, lan, minh
):
    address = f"/groups/{group_id}/partials/expenses"
    page = logged_in_client.get(address).text
    assert "Xong hết rồi" in page and "Bạn cần trả" not in page
    record(db_session, lan, group_id, [viet, lan], 60_000)
    record(db_session, viet, group_id, [viet, minh], 40_000)
    save_bank_account(db_session, lan, "VCB", "0011002233445", "Lan")
    page = logged_in_client.get(address).text
    assert "Bạn cần trả" in page and "Người khác nợ bạn" in page
    assert f'aria-label="Trả, {lan.shown_name}"' in page
    assert f'aria-label="Mình đã nhận, {minh.shown_name}"' in page
    assert "0011002233445" not in page
    debt = f"/groups/{group_id}/debts/{lan.id}"
    assert f'href="{debt}"' in page
    assert "0011002233445" in logged_in_client.get(debt).text


def test_old_bill_can_be_repeated_with_today_and_current_members(
    db_session, logged_in_client, viet, group_id, lan, minh
):
    old = record(db_session, lan, group_id, [viet, lan, minh], 60_000, day=date(2026, 1, 5))
    service.remove_member(db_session, viet.id, group_id, minh.id)
    page = logged_in_client.get(f"/groups/{group_id}/expenses/new", params={"like": old.id}).text
    assert 'value="Cơm trưa"' in page and 'value="60.000"' in page
    assert "05/01/2026" not in page and "5/1/2026" not in page
    assert page.count(" checked") == 3  # chia đều, và hai người còn trong nhóm
    assert f'action="/groups/{group_id}/expenses"' in page


def test_a_bill_of_another_group_cannot_be_repeated(db_session, logged_in_client, group_id, lan):
    other_id = service.create_group(db_session, lan.id, "Nhóm khác").id
    secret = record(db_session, lan, other_id, [lan], description="bi-mat")
    page = logged_in_client.get(f"/groups/{group_id}/expenses/new", params={"like": secret.id})
    assert page.status_code == 404


def test_date_is_folded_away_until_it_is_not_today(db_session, logged_in_client, viet, group_id):
    address = f"/groups/{group_id}/expenses"
    assert "Trả hôm nay" in logged_in_client.get(f"{address}/new").text
    old = record(db_session, viet, group_id, [viet], day=date(2026, 1, 5))
    assert "Trả hôm nay" not in logged_in_client.get(f"{address}/{old.id}/edit").text
    form = {"amount": "50k", "description": "Taxi", "spent_on": "x", "participants": [viet.id]}
    page = logged_in_client.post(address, data=form).text
    assert "Ngày chưa đúng" in page and "Trả hôm nay" not in page

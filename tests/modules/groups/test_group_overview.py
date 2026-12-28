"""Màn chi tiêu nhóm: ai nợ ai, nhắc người nợ, sổ hóa đơn, tài khoản nhận tiền."""

from datetime import UTC, date, datetime, timedelta

import pytest

from stoa_keep.core.bank_accounts import save_bank_account
from stoa_keep.core.money import Money
from stoa_keep.modules.groups import debts, expense_router, reminders, service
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


# ---------- Bảng ai nợ ai, sổ hóa đơn và tài khoản nhận tiền ----------


def test_month_total_leaves_out_other_months_and_settlements(db_session, viet, group_id, lan):
    record(db_session, viet, group_id, [viet, lan], 50_000, day=date(2026, 1, 31))
    record(db_session, viet, group_id, [viet, lan], 70_000, day=date(2026, 2, 1))
    debts.settle(db_session, lan, group_id, lan.id, viet.id, Money(60_000, "VND"))
    today = date(2026, 2, 10)
    assert expenses.get_month_total(db_session, viet.id, group_id, today) == Money(70_000, "VND")


def test_own_debts_have_a_button_and_debts_of_others_do_not(
    db_session, logged_in_client, viet, group_id, lan, minh
):
    address = f"/groups/{group_id}/partials/expenses"
    assert "Không ai nợ ai" in logged_in_client.get(address).text
    record(db_session, lan, group_id, [viet, lan, minh], 60_000)
    record(db_session, viet, group_id, [viet, minh], 40_000)
    page = logged_in_client.get(address).text
    assert f'aria-label="Trả {lan.shown_name}"' in page
    assert f'aria-label="Mình đã nhận tiền của {minh.shown_name}"' in page
    assert page.partition("<tbody>")[2].count("<tr") == 3
    assert page.partition("<tbody>")[2].partition("</tbody>")[0].count('class="button') == 2


def test_app_does_not_say_who_should_pay_next(db_session, logged_in_client, viet, group_id, lan):
    record(db_session, viet, group_id, [viet, lan])
    page = logged_in_client.get(f"/groups/{group_id}/expenses").text
    assert "tới lượt" not in page and "Tạo lại" not in page


def test_each_bill_is_one_line_that_opens_the_whole_bill(
    db_session, logged_in_client, viet, group_id, lan
):
    bill = record(db_session, lan, group_id, [viet, lan], 60_000)
    page = logged_in_client.get(f"/groups/{group_id}/expenses").text
    line = page.partition('class="bill-row"')[2].partition("</a>")[0]
    assert f"{lan.shown_name} trả trước" in line and "Phần của bạn 30.000" in line
    assert f'href="/groups/{group_id}/expenses/{bill.id}"' in page


def test_receiving_account_is_added_from_the_group_and_used_for_the_qr_code(
    db_session, logged_in_client, viet, group_id, lan
):
    record(db_session, lan, group_id, [viet, lan], 60_000)
    overview, address = f"/groups/{group_id}/expenses", f"/groups/{group_id}/bank-account"
    assert "Thêm tài khoản" in logged_in_client.get(overview).text
    form = {"bank_code": "VCB", "account_number": "12", "holder_name": "Viet"}
    response = logged_in_client.post(address, data=form, headers={"HX-Request": "true"})
    assert response.status_code == 400 and 'value="12"' in response.text
    form["account_number"] = "0011002233445"
    response = logged_in_client.post(address, data=form, headers={"HX-Request": "true"})
    assert response.headers["HX-Trigger"] == "expense-recorded, expenses-changed"
    page = logged_in_client.get(overview).text
    assert "Vietcombank 0011002233445" in page and "Thêm tài khoản" not in page
    assert "0011002233445" in logged_in_client.get(address).text
    # Tài khoản của người mình nợ chỉ hiện sau khi bấm Trả, không nằm sẵn trong bảng
    save_bank_account(db_session, lan, "MB", "99998888", "Lan")
    assert "99998888" not in logged_in_client.get(overview).text
    assert "99998888" in logged_in_client.get(f"/groups/{group_id}/debts/{lan.id}").text


def test_date_is_folded_away_until_it_is_not_today(db_session, logged_in_client, viet, group_id):
    address = f"/groups/{group_id}/expenses"
    assert "Trả hôm nay" in logged_in_client.get(f"{address}/new").text
    old = record(db_session, viet, group_id, [viet], day=date(2026, 1, 5))
    assert "Trả hôm nay" not in logged_in_client.get(f"{address}/{old.id}/edit").text
    form = {"amount": "50k", "description": "Taxi", "spent_on": "x", "participants": [viet.id]}
    page = logged_in_client.post(address, data=form).text
    assert "Ngày chưa đúng" in page and "Trả hôm nay" not in page

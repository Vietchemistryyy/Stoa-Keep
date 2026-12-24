from datetime import UTC, date, datetime

import pytest
from sqlmodel import select

from stoa_keep.core.money import Money
from stoa_keep.core.users import User
from stoa_keep.modules.groups import conversations, service
from stoa_keep.modules.groups import expense_service as expenses
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare


@pytest.fixture
def lead(logged_in_client):
    """Trưởng nhóm, đang đăng nhập trong các test qua trang web."""
    return logged_in_client.user


@pytest.fixture
def group_id(db_session, lead) -> int:
    return service.create_group(db_session, lead.id, "Nhà mình").id


@pytest.fixture
def lan(db_session, lead, group_id, make_user):
    lan = make_user("lan@example.com")
    service.add_members(db_session, lead.id, group_id, [lan.id], None)
    return lan


@pytest.fixture
def minh(db_session, lead, group_id, lan, make_user):
    minh = make_user("minh@example.com")
    service.add_members(db_session, lead.id, group_id, [minh.id], None)
    return minh


def draft(payer: User, participants: list[User], amount_minor=90_000, **changes):
    values = {
        "amount": Money(amount_minor, "VND"),
        "description": "Ăn lẩu",
        "payer_id": payer.id,
        "participant_ids": frozenset(person.id for person in participants),
    }
    return expenses.SharedExpenseDraft(**(values | changes))


def balances_of(db_session, user, group_id) -> dict[int, int]:
    return {
        balance.user_id: balance.amount.amount_minor
        for balance in expenses.list_balances(db_session, user.id, group_id)
    }


def transfers_of(db_session, user, group_id) -> list[tuple[int, int, int]]:
    balances = expenses.list_balances(db_session, user.id, group_id)
    return [
        (transfer.payer.user_id, transfer.receiver.user_id, transfer.amount.amount_minor)
        for transfer in expenses.suggest_transfers(balances)
    ]


# ---------- Chia tiền ----------


@pytest.mark.parametrize(
    ("amount", "shares"),
    [(90_000, [30_000, 30_000, 30_000]), (100_000, [33_334, 33_333, 33_333]), (2, [1, 1, 0])],
)
def test_shares_always_add_up_to_the_amount(amount, shares):
    split = expenses.split_evenly(Money(amount, "VND"), [7, 8, 9])
    assert list(split.values()) == shares


def test_expense_is_split_between_participants_only(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lead, group_id, draft(lan, [lead, lan], 100_000))
    assert balances_of(db_session, lead, group_id) == {lead.id: -50_000, lan.id: 50_000, minh.id: 0}
    [expense] = expenses.list_expenses(db_session, minh.id, group_id).expenses
    assert (expense.payer_name, expense.own_share) == (lan.shown_name, None)


def test_expense_without_date_uses_the_logical_day(db_session, lead, group_id):
    just_after_midnight = datetime(2026, 12, 16, 17, 30, tzinfo=UTC)  # 0h30 ngày 17 ở Việt Nam
    expense = expenses.record_expense(
        db_session, lead, group_id, draft(lead, [lead]), now=just_after_midnight
    )
    assert expense.spent_on == date(2026, 12, 16)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"amount": Money(1_000_000_001, "VND")}, "amount"),
        ({"amount": Money(500, "USD")}, "amount"),
        ({"description": "  "}, "description"),
        ({"description": "a" * 201}, "description"),
        ({"payer_id": 999_999}, "payer"),
        ({"participant_ids": frozenset()}, "participants"),
        ({"participant_ids": frozenset({999_999})}, "participants"),
        ({"spent_on": date(2100, 1, 1)}, "spent_on"),
    ],
)
def test_unsuitable_expense_is_refused(db_session, lead, group_id, changes, field):
    with pytest.raises(expenses.ExpenseNotRecordedError) as error:
        expenses.record_expense(db_session, lead, group_id, draft(lead, [lead], **changes))
    assert error.value.field == field
    assert db_session.exec(select(GroupExpense)).all() == []


# ---------- Ai trả ai ----------


def test_debts_are_netted_into_few_transfers(db_session, lead, group_id, lan, minh):
    everyone = [lead, lan, minh]
    expenses.record_expense(db_session, lead, group_id, draft(lead, everyone, 300_000))
    expenses.record_expense(db_session, lead, group_id, draft(lan, everyone, 90_000))
    # Việt được nhận 170.000, Lan còn trả 40.000, Minh còn trả 130.000
    assert transfers_of(db_session, lead, group_id) == [
        (minh.id, lead.id, 130_000),
        (lan.id, lead.id, 40_000),
    ]


def test_settlement_clears_the_debt_once(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft(lead, [lead, lan], 100_000))
    payment = (lan.id, lead.id, Money(50_000, "VND"))
    expenses.settle(db_session, lan, group_id, *payment)
    assert transfers_of(db_session, lead, group_id) == []
    with pytest.raises(expenses.SettlementOutdatedError):  # người nhận bấm ngay sau đó
        expenses.settle(db_session, lead, group_id, *payment)
    assert balances_of(db_session, lead, group_id) == {lead.id: 0, lan.id: 0}


def test_only_the_two_people_involved_can_settle(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lead, group_id, draft(lead, [lead, lan], 100_000))
    with pytest.raises(expenses.SettlementOutdatedError):
        expenses.settle(db_session, minh, group_id, lan.id, lead.id, Money(50_000, "VND"))
    with pytest.raises(expenses.SettlementOutdatedError):
        expenses.settle(db_session, lan, group_id, lan.id, lead.id, Money(1, "VND"))


def test_debt_stays_visible_after_someone_leaves(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft(lead, [lead, lan], 100_000))
    service.remove_member(db_session, lan.id, group_id, lan.id)
    former = expenses.list_balances(db_session, lead.id, group_id)[-1]
    assert (former.user_id, former.is_member, former.amount.amount_minor) == (
        lan.id,
        False,
        -50_000,
    )
    expenses.settle(db_session, lead, group_id, lan.id, lead.id, Money(50_000, "VND"))
    balances = expenses.list_balances(db_session, lead.id, group_id)
    assert [balance.user_id for balance in balances] == [lead.id]


def test_balances_still_cancel_out_after_an_account_is_deleted(
    db_session, lead, group_id, lan, minh
):
    expenses.record_expense(db_session, minh, group_id, draft(lead, [lead, lan, minh], 90_000))
    db_session.delete(minh)
    db_session.commit()
    db_session.expire_all()
    assert balances_of(db_session, lead, group_id) == {lead.id: 30_000, lan.id: -30_000}
    assert db_session.exec(select(GroupExpense)).one().recorded_by is None


# ---------- Quyền ----------


def test_recorder_payer_or_lead_can_delete(db_session, lead, group_id, lan, minh):
    expense = expenses.record_expense(db_session, lead, group_id, draft(lan, [lan, minh]))
    with pytest.raises(service.GroupLeadRequiredError):
        expenses.delete_expense(db_session, minh.id, group_id, expense.id)
    [seen_by_minh] = expenses.list_expenses(db_session, minh.id, group_id).expenses
    [seen_by_lan] = expenses.list_expenses(db_session, lan.id, group_id).expenses
    assert (seen_by_minh.can_delete, seen_by_lan.can_delete) == (False, True)
    expenses.delete_expense(db_session, lan.id, group_id, expense.id)
    db_session.expire_all()
    assert db_session.exec(select(GroupExpenseShare)).all() == []


def test_outsider_cannot_reach_expenses_even_through_own_group(
    db_session, lead, group_id, make_user
):
    expense = expenses.record_expense(db_session, lead, group_id, draft(lead, [lead]))
    outsider = make_user("nguoi-ngoai@example.com")
    own_group_id = service.create_group(db_session, outsider.id, "Nhóm riêng").id
    with pytest.raises(service.GroupNotFoundError):
        expenses.list_balances(db_session, outsider.id, group_id)
    with pytest.raises(service.GroupNotFoundError):
        expenses.record_expense(db_session, outsider, group_id, draft(lead, [lead]))
    with pytest.raises(expenses.GroupExpenseNotFoundError):
        expenses.delete_expense(db_session, outsider.id, own_group_id, expense.id)


# ---------- Trang web ----------


def test_expense_is_recorded_settled_and_deleted_through_the_page(
    logged_in_client, db_session, lead, group_id, lan
):
    url = f"/groups/{group_id}/expenses"
    form = {"amount": "100k", "description": "Ăn <b>lẩu</b>", "payer": lan.id}
    page = logged_in_client.post(url, data=form | {"participants": [lead.id, lan.id]})
    assert page.status_code == 200
    assert "Ăn &lt;b&gt;lẩu" in page.text and "phần bạn 50.000 ₫" in page.text
    assert "còn trả 50.000 ₫" in page.text and "Mình đã trả" in page.text

    payment = {"payer": lead.id, "receiver": lan.id, "amount_minor": 50_000}
    page = logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert "Không ai nợ ai" in page.text
    page = logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert page.status_code == 400 and "Số nợ vừa thay đổi" in page.text

    for expense in expenses.list_expenses(db_session, lead.id, group_id).expenses:
        page = logged_in_client.post(f"{url}/{expense.id}/delete")
    assert "Chưa có khoản nào" in page.text


def test_form_problems_keep_what_was_typed(logged_in_client, lead, group_id, lan):
    url = f"/groups/{group_id}/expenses"
    form = {"amount": "abc", "description": "Taxi", "payer": lan.id, "spent_on": "32/1/2026"}
    page = logged_in_client.post(url, data=form)
    assert page.status_code == 400
    assert "Viết số tiền như" in page.text and "Ngày chưa đúng" in page.text
    assert 'value="Taxi"' in page.text and f'value="{lan.id}" selected' in page.text
    page = logged_in_client.post(url, data=form | {"amount": "50k", "spent_on": ""})
    assert page.status_code == 400 and "ít nhất một người tham gia" in page.text


def test_older_expenses_are_on_their_own_page(logged_in_client, db_session, lead, group_id):
    for number in range(51):
        expenses.record_expense(
            db_session, lead, group_id, draft(lead, [lead], description=f"Khoản {number}.")
        )
    page = logged_in_client.get(f"/groups/{group_id}/expenses")
    assert "Khoản 0." not in page.text and "Khoản 50." in page.text
    oldest_shown = expenses.list_expenses(db_session, lead.id, group_id).expenses[-1].id
    page = logged_in_client.get(f"/groups/{group_id}/expenses", params={"before": oldest_shown})
    assert "Khoản 0." in page.text and "Khoản 50." not in page.text


# ---------- Trong cuộc trò chuyện ----------


def test_conversation_shows_what_the_viewer_owes(logged_in_client, db_session, lead, group_id, lan):
    for path in [f"/groups/{group_id}", f"/groups/{group_id}/partials/window"]:
        assert "Không ai nợ ai" in logged_in_client.get(path).text
    expenses.record_expense(db_session, lan, group_id, draft(lan, [lead, lan], 100_000))
    for path in [f"/groups/{group_id}", f"/groups/{group_id}/partials/window"]:
        page = logged_in_client.get(path).text
        assert f"Bạn cần trả {lan.shown_name} <strong>50.000 ₫</strong>" in page


def test_conversation_adds_up_what_several_people_owe(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    expenses.record_expense(db_session, lead, group_id, draft(lead, [lead, lan, minh], 300_000))
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert "2 người cần trả bạn <strong>200.000 ₫</strong>" in page


def test_direct_chat_has_no_expense_strip(logged_in_client, db_session, lead, lan):
    direct_id = conversations.open_direct_chat(db_session, lead.id, lan.id)
    for path in [f"/groups/{direct_id}", f"/groups/{direct_id}/partials/window"]:
        assert 'id="group-expense-strip"' not in logged_in_client.get(path).text


def test_recording_in_the_conversation_returns_the_new_debts(logged_in_client, lead, group_id, lan):
    response = logged_in_client.post(
        f"/groups/{group_id}/partials/expenses",
        data={
            "amount": "100k",
            "description": "Mua rau",
            "payer": lead.id,
            "participants": [lead.id, lan.id],
        },
    )
    assert response.status_code == 200
    assert response.headers["HX-Trigger"] == "expense-recorded"
    assert f"{lan.shown_name} cần trả bạn <strong>50.000 ₫</strong>" in response.text
    assert "Mua rau" in response.text and "<html" not in response.text


def test_unsuitable_expense_in_the_conversation_keeps_what_was_typed(
    logged_in_client, db_session, lead, group_id, lan
):
    response = logged_in_client.post(
        f"/groups/{group_id}/partials/expenses",
        data={
            "amount": "nhiều",
            "description": "Mua rau",
            "payer": lan.id,
            "participants": [lan.id],
        },
    )
    assert response.status_code == 400 and "HX-Trigger" not in response.headers
    assert 'value="Mua rau"' in response.text and "Viết số tiền như" in response.text
    assert f'<option value="{lan.id}" selected>' in response.text
    assert db_session.exec(select(GroupExpense)).all() == []


def test_settling_in_the_conversation_works_once(logged_in_client, db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft(lead, [lead, lan], 100_000))
    payment = {"payer": lan.id, "receiver": lead.id, "amount_minor": 50_000}
    address = f"/groups/{group_id}/partials/settlements"
    assert "Không ai nợ ai" in logged_in_client.post(address, data=payment).text
    repeated = logged_in_client.post(address, data=payment)
    assert repeated.status_code == 400 and "Số nợ vừa thay đổi" in repeated.text


def test_only_expense_activity_refreshes_the_debts(
    logged_in_client, db_session, lead, group_id, lan
):
    address = f"/groups/{group_id}/partials/changes"
    before_message = service.get_group(db_session, lead.id, group_id).last_revision
    service.send_message(db_session, lan.id, group_id, "Tối nay ăn gì?")
    response = logged_in_client.get(address, params={"after": before_message})
    assert response.status_code == 200 and "HX-Trigger" not in response.headers
    expenses.record_expense(db_session, lan, group_id, draft(lan, [lead, lan]))
    response = logged_in_client.get(address, params={"after": before_message + 1})
    assert response.headers["HX-Trigger"] == "expenses-changed"
    assert "data-opens-expenses" in response.text

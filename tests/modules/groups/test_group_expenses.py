from datetime import UTC, date, datetime

import pytest
from sqlmodel import select

from stoa_keep.core.money import Money
from stoa_keep.core.users import User
from stoa_keep.modules.groups import bills, conversations, debts, service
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


def draft(participants: list[User], amount_minor=90_000, **changes):
    values = {
        "amount": Money(amount_minor, "VND"),
        "description": "Ăn lẩu",
        "participant_ids": frozenset(person.id for person in participants),
    }
    return expenses.SharedExpenseDraft(**(values | changes))


def to_pay(db_session, user, group_id) -> dict[int, int]:
    """Người này còn phải trả ai bao nhiêu; số âm là được nhận."""
    return {
        debt.user_id: debt.to_pay.amount_minor
        for debt in debts.list_debts(db_session, user.id, group_id)
    }


def bill_of(db_session, viewer, group_id, expense_id) -> bills.Bill:
    return bills.list_bills(db_session, viewer.id, group_id, [expense_id])[expense_id]


def pinned(db_session, viewer: User, group_id: int) -> list[int]:
    return [bill.id for bill in expenses.list_pinned_bills(db_session, viewer.id, group_id)]


def vnd(amount_minor: int) -> Money:
    return Money(amount_minor, "VND")


def items_draft(items: dict[int, int], amount_minor: int):
    return expenses.SharedExpenseDraft(
        vnd(amount_minor),
        "Cơm trưa",
        frozenset(items),
        split_method="items",
        parts={user_id: vnd(item) for user_id, item in items.items()},
    )


# ---------- Chia tiền ----------


@pytest.mark.parametrize(
    ("amount", "shares"),
    [(90_000, [30_000, 30_000, 30_000]), (100_000, [33_334, 33_333, 33_333]), (2, [1, 1, 0])],
)
def test_shares_always_add_up_to_the_amount(amount, shares):
    split = bills.split_evenly(Money(amount, "VND"), [7, 8, 9])
    assert list(split.values()) == shares


@pytest.mark.parametrize(
    ("amount", "items", "shares"),
    [
        # Hóa đơn 390.000 đồng, sau giảm giá còn 266.600
        (
            266_600,
            [70_000, 58_000, 58_000, 54_000, 96_000, 54_000],
            [47_851, 39_648, 39_648, 36_914, 65_625, 36_914],
        ),
        (110_000, [60_000, 40_000], [66_000, 44_000]),  # có phụ thu
        (100, [1, 1, 1], [34, 33, 33]),
    ],
)
def test_discount_is_shared_in_proportion_to_the_items(amount, items, shares):
    split = bills.split_by_items(vnd(amount), dict(enumerate(items)))
    assert list(split.values()) == shares
    assert sum(shares) == amount


def test_expense_is_split_between_participants_only(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 100_000))
    assert to_pay(db_session, lead, group_id) == {lan.id: 50_000}
    assert to_pay(db_session, minh, group_id) == {}
    [bill] = expenses.list_expenses(db_session, minh.id, group_id).expenses
    assert (bill.payer_name, bill.own_share) == (lan.shown_name, None)


def test_typed_amounts_are_kept_for_editing(db_session, lead, group_id, lan):
    items = {lead.id: 60_000, lan.id: 40_000}
    expense = expenses.record_expense(db_session, lan, group_id, items_draft(items, 80_000))
    bill = bill_of(db_session, lead, group_id, expense.id)
    assert [(share.amount, share.item) for share in bill.shares] == [
        (vnd(48_000), vnd(60_000)),
        (vnd(32_000), vnd(40_000)),
    ]
    assert bill.item_total == vnd(100_000)


def test_bill_saved_as_exact_amounts_is_still_shown_and_edited(
    logged_in_client, db_session, lead, group_id, lan
):
    """Bản trước #261 có cách chia "Tự nhập", lưu là "exact" và không có tiền món."""
    items = {lead.id: 70_000, lan.id: 10_000}
    expense = expenses.record_expense(db_session, lead, group_id, items_draft(items, 80_000))
    expense.split_method = "exact"
    for share in db_session.exec(select(GroupExpenseShare)).all():
        share.item_minor = None
    db_session.commit()
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(10_000))
    bill = bill_of(db_session, lead, group_id, expense.id)
    assert [share.amount.amount_minor for share in bill.shares] == [70_000, 10_000]
    assert bill.item_total == bill.amount

    page = logged_in_client.get(f"/groups/{group_id}/expenses/{expense.id}/edit").text
    assert 'value="items" checked' in page and 'value="70.000"' in page
    expenses.edit_expense(db_session, lead, group_id, expense.id, items_draft(items, 80_000))
    assert bill_of(db_session, lead, group_id, expense.id).is_fully_paid


def test_expense_without_date_uses_the_logical_day(db_session, lead, group_id):
    just_after_midnight = datetime(2026, 12, 16, 17, 30, tzinfo=UTC)  # 0h30 ngày 17 ở Việt Nam
    expense = expenses.record_expense(
        db_session, lead, group_id, draft([lead]), now=just_after_midnight
    )
    assert expense.spent_on == date(2026, 12, 16)


@pytest.mark.parametrize(
    ("changes", "field"),
    [
        ({"amount": Money(1_000_000_001, "VND")}, "amount"),
        ({"amount": Money(500, "USD")}, "amount"),
        ({"description": "  "}, "description"),
        ({"description": "a" * 201}, "description"),
        ({"participant_ids": frozenset()}, "participants"),
        ({"participant_ids": frozenset({999_999})}, "participants"),
        ({"spent_on": date(2100, 1, 1)}, "spent_on"),
    ],
)
def test_unsuitable_expense_is_refused(db_session, lead, group_id, changes, field):
    with pytest.raises(expenses.ExpenseNotRecordedError) as error:
        expenses.record_expense(db_session, lead, group_id, draft([lead], **changes))
    assert error.value.field == field
    assert db_session.exec(select(GroupExpense)).all() == []


# ---------- Ai trả ai ----------


def test_debts_are_kept_between_the_two_people_involved(db_session, lead, group_id, lan, minh):
    everyone = [lead, lan, minh]
    expenses.record_expense(db_session, lead, group_id, draft(everyone, 300_000))
    expenses.record_expense(db_session, lan, group_id, draft(everyone, 90_000))
    # Lan nợ Việt 100.000 và Việt nợ lại 30.000; Minh trả riêng từng người đã trả tiền cho mình
    assert to_pay(db_session, lan, group_id) == {lead.id: 70_000, minh.id: -30_000}
    assert to_pay(db_session, minh, group_id) == {lead.id: 100_000, lan.id: 30_000}
    assert to_pay(db_session, lead, group_id) == {lan.id: -70_000, minh.id: -100_000}


def test_settlement_clears_the_debt_once(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    assert not bill_of(db_session, lan, group_id, expense.id).is_fully_paid
    payment = (lan.id, lead.id, vnd(50_000))
    debts.settle(db_session, lan, group_id, *payment)
    assert to_pay(db_session, lead, group_id) == {}
    assert bill_of(db_session, lan, group_id, expense.id).is_fully_paid
    with pytest.raises(debts.SettlementOutdatedError):  # người nhận bấm ngay sau đó
        debts.settle(db_session, lead, group_id, *payment)


def test_part_payment_keeps_the_rest_owed_until_it_is_paid(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 1_000_000))
    pair = (lan.id, lead.id)
    debts.settle(db_session, lan, group_id, *pair, vnd(500_000), part=vnd(200_000))
    assert to_pay(db_session, lan, group_id) == {lead.id: 300_000}
    assert group_table(db_session, lead, group_id) == [(lan.id, 300_000, lead.id)]
    assert not bill_of(db_session, lan, group_id, expense.id).is_fully_paid

    with pytest.raises(debts.SettlementOutdatedError):  # bấm hai lần
        debts.settle(db_session, lan, group_id, *pair, vnd(500_000), part=vnd(200_000))

    debts.settle(db_session, lead, group_id, *pair, vnd(300_000))
    assert to_pay(db_session, lan, group_id) == {}
    assert bill_of(db_session, lan, group_id, expense.id).is_fully_paid


def test_undoing_a_part_payment_brings_the_whole_debt_back(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    payment = debts.settle(
        db_session, lan, group_id, lan.id, lead.id, vnd(50_000), part=vnd(20_000)
    )
    expenses.delete_expense(db_session, lead.id, group_id, payment.id)
    [debt] = debts.list_debts(db_session, lan.id, group_id)
    assert (debt.to_pay, debt.carried) == (vnd(50_000), vnd(0))


def test_part_payment_counts_against_what_is_left_after_offsetting(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 200_000))
    expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 80_000))
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(60_000), part=vnd(25_000))
    assert to_pay(db_session, lan, group_id) == {lead.id: 35_000}


@pytest.mark.parametrize("part", [-10_000, 0, 50_000, 60_000])
def test_part_payment_must_be_less_than_the_debt(db_session, lead, group_id, lan, part):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    with pytest.raises(debts.SettlementOutdatedError):
        debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(50_000), part=vnd(part))
    assert to_pay(db_session, lan, group_id) == {lead.id: 50_000}


def test_settling_offsets_what_the_other_side_owes(db_session, lead, group_id, lan, minh):
    lunch = expenses.record_expense(db_session, lead, group_id, draft([lead, lan, minh], 150_000))
    coffee = expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 60_000))
    [debt] = [
        item for item in debts.list_debts(db_session, lan.id, group_id) if item.user_id == lead.id
    ]
    assert (debt.own_total, debt.their_total, debt.to_pay) == (
        vnd(50_000),
        vnd(30_000),
        vnd(20_000),
    )
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(20_000))
    assert to_pay(db_session, lan, group_id) == {}
    assert bill_of(db_session, lead, group_id, coffee.id).is_fully_paid
    lunch_bill = bill_of(db_session, lead, group_id, lunch.id)
    assert (lunch_bill.paid_count, len(lunch_bill.debtor_shares)) == (1, 2)  # còn Minh


def test_settling_in_full_leaves_the_other_direction_open(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    coffee = expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 60_000))
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(50_000), offsets_debts=False)
    assert to_pay(db_session, lead, group_id) == {lan.id: 30_000}
    assert not bill_of(db_session, lead, group_id, coffee.id).is_fully_paid


def test_equal_debts_cancel_out_without_a_payment(db_session, lead, group_id, lan):
    first = expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 60_000))
    expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 60_000))
    assert to_pay(db_session, lead, group_id) == {lan.id: 0}
    assert debts.settle(db_session, lead, group_id, lead.id, lan.id, vnd(0)) is None
    assert to_pay(db_session, lead, group_id) == {}
    assert bill_of(db_session, lead, group_id, first.id).is_fully_paid
    assert len(expenses.list_expenses(db_session, lead.id, group_id).expenses) == 2
    with pytest.raises(debts.SettlementOutdatedError):
        debts.settle(db_session, lead, group_id, lead.id, lan.id, vnd(0))


def group_table(db_session, viewer, group_id) -> list[tuple[int, int, int]]:
    """Bảng nợ cả nhóm: (người nợ, số tiền, chủ nợ)."""
    return [
        (debt.debtor_id, debt.amount.amount_minor, debt.creditor_id)
        for debt in debts.list_group_debts(db_session, viewer.id, group_id)
    ]


def test_group_table_has_one_line_for_two_people_who_owe_each_other(
    db_session, lead, group_id, lan, minh
):
    everyone = [lead, lan, minh]
    expenses.record_expense(db_session, lead, group_id, draft(everyone, 300_000))
    expenses.record_expense(db_session, lan, group_id, draft(everyone, 90_000))
    assert group_table(db_session, minh, group_id) == [
        (minh.id, 100_000, lead.id),
        (minh.id, 30_000, lan.id),
        (lan.id, 70_000, lead.id),
    ]
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(70_000))
    assert (lan.id, 70_000, lead.id) not in group_table(db_session, minh, group_id)


def test_group_table_turns_around_when_a_paid_bill_is_deleted(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lan], 50_000))
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(50_000))
    assert group_table(db_session, lead, group_id) == []
    expenses.delete_expense(db_session, lead.id, group_id, expense.id)
    assert group_table(db_session, lead, group_id) == [(lead.id, 50_000, lan.id)]


def test_only_the_two_people_involved_can_settle(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    for user, amount in [(minh, 50_000), (lan, 1), (lan, -50_000)]:
        with pytest.raises(debts.SettlementOutdatedError):
            debts.settle(db_session, user, group_id, lan.id, lead.id, vnd(amount))


def test_deleting_a_settlement_reopens_the_bills_it_paid(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    settlement = debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(50_000))
    expenses.delete_expense(db_session, lan.id, group_id, settlement.id)
    assert to_pay(db_session, lan, group_id) == {lead.id: 50_000}
    assert not bill_of(db_session, lan, group_id, expense.id).is_fully_paid


def test_debt_stays_visible_after_someone_leaves(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    service.remove_member(db_session, lan.id, group_id, lan.id)
    [debt] = debts.list_debts(db_session, lead.id, group_id)
    assert (debt.user_id, debt.is_member, debt.to_pay) == (lan.id, False, vnd(-50_000))
    debts.settle(db_session, lead, group_id, lan.id, lead.id, vnd(50_000))
    assert debts.list_debts(db_session, lead.id, group_id) == []


def test_debts_still_match_after_an_account_is_deleted(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan, minh], 90_000))
    db_session.exec(select(GroupExpense)).one().recorded_by = minh.id  # ghi hộ ở bản cũ
    db_session.delete(minh)
    db_session.commit()
    db_session.expire_all()
    assert to_pay(db_session, lead, group_id) == {lan.id: -30_000}
    assert db_session.exec(select(GroupExpense)).one().recorded_by is None


# ---------- Khoản ghi trước ADR-0047 ----------


@pytest.fixture
def old_expenses(db_session, lead, group_id, lan, minh) -> list[GroupExpense]:
    """Hai khoản được bù trừ chung cả nhóm: Minh còn trả Việt 130.000, Lan còn trả Việt 40.000."""
    recorded = [
        expenses.record_expense(db_session, payer, group_id, draft([lead, lan, minh], amount))
        for payer, amount in [(lead, 300_000), (lan, 90_000)]
    ]
    for expense in recorded:
        expense.is_netted_in_group = True
        db_session.add(expense)
    db_session.commit()
    return recorded


def test_old_debts_are_still_netted_across_the_group(
    db_session, lead, group_id, lan, minh, old_expenses
):
    assert to_pay(db_session, lead, group_id) == {minh.id: -130_000, lan.id: -40_000}
    assert to_pay(db_session, minh, group_id) == {lead.id: 130_000}
    debts.settle(db_session, minh, group_id, minh.id, lead.id, vnd(130_000))
    assert to_pay(db_session, minh, group_id) == {}
    assert to_pay(db_session, lan, group_id) == {lead.id: 40_000}


def test_group_table_matches_what_each_person_sees(
    db_session, lead, group_id, lan, minh, old_expenses
):
    expenses.record_expense(db_session, minh, group_id, draft([lead, lan, minh], 60_000))
    service.remove_member(db_session, lan.id, group_id, lan.id)
    table = group_table(db_session, lead, group_id)
    for person in (lead, minh):
        assert to_pay(db_session, person, group_id) == {
            creditor: amount for debtor, amount, creditor in table if debtor == person.id
        } | {debtor: -amount for debtor, amount, creditor in table if creditor == person.id}


def test_old_debts_are_paid_together_with_new_bills(db_session, lead, group_id, lan, old_expenses):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 20_000))
    [debt] = debts.list_debts(db_session, lan.id, group_id)
    assert (debt.carried, debt.to_pay) == (vnd(40_000), vnd(50_000))


# ---------- Sửa ----------


def test_editing_a_paid_bill_only_asks_for_the_difference(db_session, lead, group_id, lan, minh):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan, minh], 90_000))
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(30_000))
    expenses.edit_expense(
        db_session,
        lead,
        group_id,
        expense.id,
        draft([lead, lan, minh], 120_000, description="Ăn lẩu, thêm rau"),
    )
    assert to_pay(db_session, lan, group_id) == {lead.id: 10_000}
    bill = bill_of(db_session, lan, group_id, expense.id)
    assert (bill.description, bill.amount, bill.paid_count) == ("Ăn lẩu, thêm rau", vnd(120_000), 0)


def test_renaming_a_bill_keeps_who_has_paid(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan]))
    debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(45_000))
    renamed = draft([lead, lan], description="Ăn nướng")
    expenses.edit_expense(db_session, lead, group_id, expense.id, renamed)
    assert bill_of(db_session, lead, group_id, expense.id).is_fully_paid


def test_former_member_stays_in_an_edited_bill(db_session, lead, group_id, lan):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 60_000))
    service.remove_member(db_session, lan.id, group_id, lan.id)
    expenses.edit_expense(db_session, lead, group_id, expense.id, draft([lead, lan], 80_000))
    assert to_pay(db_session, lead, group_id) == {lan.id: -40_000}


def test_settlements_cannot_be_edited(db_session, lead, group_id, lan):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 60_000))
    settlement = debts.settle(db_session, lan, group_id, lan.id, lead.id, vnd(30_000))
    with pytest.raises(expenses.GroupExpenseNotFoundError):
        expenses.edit_expense(db_session, lead, group_id, settlement.id, draft([lead]))


# ---------- Quyền ----------


def test_only_who_paid_can_change_a_bill(logged_in_client, db_session, lead, group_id, lan, minh):
    """Trưởng nhóm, hay người từng ghi hộ ở bản cũ, cũng không đổi được món nợ của người khác."""
    expense = expenses.record_expense(db_session, lan, group_id, draft([lead, lan, minh]))
    expense.recorded_by = minh.id
    db_session.commit()
    for user in (lead, minh):
        with pytest.raises(expenses.ExpenseOwnerRequiredError):
            expenses.edit_expense(db_session, user, group_id, expense.id, draft([lan]))
        with pytest.raises(expenses.ExpenseOwnerRequiredError):
            expenses.delete_expense(db_session, user.id, group_id, expense.id)
        assert not bill_of(db_session, user, group_id, expense.id).can_change
    db_session.rollback()  # nhả khóa nhóm mà các lần bị từ chối ở trên còn giữ
    address = f"/groups/{group_id}/expenses/{expense.id}"
    assert f"{address}/edit" not in logged_in_client.get(f"/groups/{group_id}/expenses").text
    assert logged_in_client.get(f"{address}/edit").status_code == 403
    assert logged_in_client.post(f"{address}/edit", data={"amount": "1k"}).status_code == 403
    assert logged_in_client.post(f"{address}/delete").status_code == 403

    assert bill_of(db_session, lan, group_id, expense.id).can_change
    expenses.delete_expense(db_session, lan.id, group_id, expense.id)
    db_session.expire_all()
    assert db_session.exec(select(GroupExpenseShare)).all() == []


def test_nobody_can_record_a_bill_in_the_name_of_someone_else(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    form = {"amount": "90k", "description": "Taxi", "payer": lan.id, "participants": [minh.id]}
    logged_in_client.post(f"/groups/{group_id}/expenses", data=form)
    [bill] = expenses.list_expenses(db_session, lead.id, group_id).expenses
    assert bill.payer_id == lead.id
    assert to_pay(db_session, lan, group_id) == {}


def test_both_sides_of_a_payment_can_undo_it_but_nobody_else(db_session, lead, group_id, lan, minh):
    expenses.record_expense(db_session, lan, group_id, draft([lan, minh], 60_000))
    for undoing in (lan, minh):
        payment = debts.settle(db_session, minh, group_id, minh.id, lan.id, vnd(30_000))
        with pytest.raises(expenses.ExpenseOwnerRequiredError):
            expenses.delete_expense(db_session, lead.id, group_id, payment.id)
        expenses.delete_expense(db_session, undoing.id, group_id, payment.id)
        assert to_pay(db_session, minh, group_id) == {lan.id: 30_000}


def test_outsider_cannot_reach_expenses_even_through_own_group(
    db_session, lead, group_id, make_user
):
    expense = expenses.record_expense(db_session, lead, group_id, draft([lead]))
    outsider = make_user("nguoi-ngoai@example.com")
    own_group_id = service.create_group(db_session, outsider.id, "Nhóm riêng").id
    with pytest.raises(service.GroupNotFoundError):
        debts.list_debts(db_session, outsider.id, group_id)
    with pytest.raises(service.GroupNotFoundError):
        debts.list_group_debts(db_session, outsider.id, group_id)
    with pytest.raises(service.GroupNotFoundError):
        expenses.record_expense(db_session, outsider, group_id, draft([lead]))
    with pytest.raises(expenses.GroupExpenseNotFoundError):
        expenses.delete_expense(db_session, outsider.id, own_group_id, expense.id)


# ---------- Trang web ----------


def test_expense_is_recorded_settled_and_deleted_through_the_page(
    logged_in_client, db_session, lead, group_id, lan
):
    url = f"/groups/{group_id}/expenses"
    form = {"amount": "100k", "description": "Ăn <b>lẩu</b>"}
    page = logged_in_client.post(url, data=form | {"participants": [lead.id, lan.id]})
    assert page.status_code == 200
    assert "Ăn &lt;b&gt;lẩu" in page.text and "1 người chưa trả đủ" in page.text

    page = logged_in_client.get(f"/groups/{group_id}/debts/{lan.id}").text
    assert "Mình đã nhận 50.000 ₫" in page
    payment = {"payer": lan.id, "receiver": lead.id, "amount_minor": 50_000}
    page = logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert "Không ai nợ ai" in page.text and "Đã trả đủ" in page.text
    page = logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert page.status_code == 400 and "Số nợ vừa thay đổi" in page.text

    for expense in expenses.list_expenses(db_session, lead.id, group_id).expenses:
        page = logged_in_client.post(f"{url}/{expense.id}/delete")
    assert "Chưa có hóa đơn nào" in page.text


def test_part_payment_is_chosen_and_recorded_through_the_page(
    logged_in_client, db_session, lead, group_id, lan
):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 1_000_000))
    address = f"/groups/{group_id}/debts/{lan.id}"
    assert "Mới nhận một phần" in logged_in_client.get(address).text

    page = logged_in_client.get(address, params={"part": "200k"}).text
    assert "Mình đã nhận 200.000 ₫" in page and "300.000 ₫" in page
    payment = {"payer": lan.id, "receiver": lead.id, "amount_minor": 500_000, "part_minor": 200_000}
    page = logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert page.status_code == 200
    assert to_pay(db_session, lead, group_id) == {lan.id: -300_000}

    page = logged_in_client.get(address).text
    assert "Trừ phần đã trả" in page and "Mình đã nhận 300.000 ₫" in page
    assert "Không trừ" not in page  # chỉ có một chiều nợ


@pytest.mark.parametrize(
    ("typed", "message"),
    [
        ("nhiều", "Viết số tiền như"),
        ("0", "Viết số tiền như"),
        ("60k", "Chỉ còn nợ 50.000 ₫"),
    ],
)
def test_unusable_part_payment_is_explained_next_to_the_field(
    logged_in_client, db_session, lead, group_id, lan, typed, message
):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan], 100_000))
    page = logged_in_client.get(f"/groups/{group_id}/debts/{lan.id}", params={"part": typed})
    assert page.status_code == 400
    assert message in page.text and f'value="{typed}"' in page.text


def test_form_problems_keep_what_was_typed(logged_in_client, lead, group_id, lan):
    url = f"/groups/{group_id}/expenses"
    form = {"amount": "abc", "description": "Taxi", "spent_on": "32/1/2026"}
    page = logged_in_client.post(url, data=form)
    assert page.status_code == 400
    assert "Viết số tiền như" in page.text and "Ngày chưa đúng" in page.text
    assert 'value="Taxi"' in page.text
    page = logged_in_client.post(url, data=form | {"amount": "50k", "spent_on": ""})
    assert page.status_code == 400 and "ít nhất một người để chia" in page.text


def test_items_are_typed_edited_and_shown_again_in_the_form(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    url = f"/groups/{group_id}/expenses"
    form = {
        "amount": "80k",
        "description": "Cơm trưa",
        "split_method": "items",
        "participants": [lead.id, lan.id, minh.id],
        "part_owners": [lead.id, lan.id, minh.id],
        "parts": ["60k", "40.000", ""],
    }
    assert logged_in_client.post(url, data=form).status_code == 200
    [bill] = expenses.list_expenses(db_session, lead.id, group_id).expenses
    assert [share.amount.amount_minor for share in bill.shares] == [48_000, 32_000]
    page = logged_in_client.get(f"{url}/{bill.id}/edit").text
    assert 'value="60.000"' in page and 'value="items" checked' in page

    problem = logged_in_client.post(f"{url}/{bill.id}/edit", data=form | {"parts": ["x", "1k", ""]})
    assert problem.status_code == 400 and "Chưa hiểu số tiền x" in problem.text
    # Để trống tổng thì lấy tổng các món
    logged_in_client.post(f"{url}/{bill.id}/edit", data=form | {"amount": ""})
    db_session.expire_all()
    [bill] = expenses.list_expenses(db_session, lead.id, group_id).expenses
    assert (bill.amount, bill.own_share.amount) == (vnd(100_000), vnd(60_000))


def test_shorthand_amounts_are_understood_in_the_bill_form(
    logged_in_client, db_session, lead, group_id, lan
):
    form = {
        "amount": "4.500k",
        "description": "Thuê nhà",
        "split_method": "items",
        "participants": [lead.id, lan.id],
        "part_owners": [lead.id, lan.id],
        "parts": ["3.500k", "1tr"],
    }
    assert logged_in_client.post(f"/groups/{group_id}/expenses", data=form).status_code == 200
    [bill] = expenses.list_expenses(db_session, lead.id, group_id).expenses
    assert bill.amount == vnd(4_500_000)
    assert [share.amount for share in bill.shares] == [vnd(3_500_000), vnd(1_000_000)]


def test_money_typed_for_someone_left_out_is_not_counted(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    form = {
        "amount": "",
        "description": "Cơm trưa",
        "split_method": "items",
        "participants": [lead.id, lan.id],
        "part_owners": [lead.id, lan.id, minh.id],
        "parts": ["10k", "20k", "chưa rõ"],
    }
    assert logged_in_client.post(f"/groups/{group_id}/expenses", data=form).status_code == 200
    [bill] = expenses.list_expenses(db_session, lead.id, group_id).expenses
    assert bill.amount == vnd(30_000)
    assert [share.user_id for share in bill.shares] == [lead.id, lan.id]


def test_debts_of_the_whole_group_are_shown_to_every_member(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    expenses.record_expense(db_session, lan, group_id, draft([lan, minh], 80_000))
    for address in ("expenses", "partials/expenses"):
        page = logged_in_client.get(f"/groups/{group_id}/{address}").text
        table = page.partition('class="group-debts"')[2].partition("</table>")[0]
        assert minh.shown_name in table and "40.000 ₫" in table and lan.shown_name in table


def test_older_expenses_are_on_their_own_page(logged_in_client, db_session, lead, group_id):
    for number in range(51):
        expenses.record_expense(
            db_session, lead, group_id, draft([lead], description=f"Khoản {number}.")
        )
    page = logged_in_client.get(f"/groups/{group_id}/expenses")
    assert "Khoản 0." not in page.text and "Khoản 50." in page.text
    oldest_shown = expenses.list_expenses(db_session, lead.id, group_id).expenses[-1].id
    page = logged_in_client.get(f"/groups/{group_id}/expenses", params={"before": oldest_shown})
    assert "Khoản 0." in page.text and "Khoản 50." not in page.text


# ---------- Trong cuộc trò chuyện ----------


def test_conversation_shows_what_the_viewer_owes(logged_in_client, db_session, lead, group_id, lan):
    for path in [f"/groups/{group_id}", f"/groups/{group_id}/partials/window"]:
        assert "Bạn không nợ ai" in logged_in_client.get(path).text
    expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 100_000))
    for path in [f"/groups/{group_id}", f"/groups/{group_id}/partials/window"]:
        page = logged_in_client.get(path).text
        assert f"Bạn nợ {lan.shown_name} <strong>50.000 ₫</strong>" in page


def test_conversation_adds_up_what_several_people_owe(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    expenses.record_expense(db_session, lead, group_id, draft([lead, lan, minh], 300_000))
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert "2 người nợ bạn <strong>200.000 ₫</strong>" in page


def test_direct_chat_has_no_bills(logged_in_client, db_session, lead, lan):
    direct_id = conversations.open_direct_chat(db_session, lead.id, lan.id)
    for path in [f"/groups/{direct_id}", f"/groups/{direct_id}/partials/window"]:
        page = logged_in_client.get(path).text
        assert 'id="group-expense-strip"' not in page and 'class="new-bill"' not in page


def test_dialog_receives_only_the_slip_and_closes_when_saved(logged_in_client, lead, group_id, lan):
    in_place = {"HX-Request": "true"}
    for path in ["expenses/new", f"debts/{lan.id}"]:
        response = logged_in_client.get(f"/groups/{group_id}/{path}", headers=in_place)
        assert "<html" not in response.text and "data-closes-slip" in response.text
        assert response.headers["Vary"] == "HX-Request"
        assert "<html" in logged_in_client.get(f"/groups/{group_id}/{path}").text
    form = {"amount": "100k", "description": "Rau", "participants": [lead.id]}
    address = f"/groups/{group_id}/expenses"
    problem = logged_in_client.post(address, data=form | {"amount": "nhiều"}, headers=in_place)
    assert problem.status_code == 400 and "HX-Trigger" not in problem.headers
    assert 'value="Rau"' in problem.text and "<html" not in problem.text
    saved = logged_in_client.post(address, data=form, headers=in_place)
    assert (saved.status_code, saved.headers["HX-Trigger"]) == (204, "expense-recorded")


def test_new_bill_is_one_line_in_the_conversation_and_opens_the_whole_bill(
    logged_in_client, db_session, lead, group_id, lan
):
    def changes_after(revision: int) -> str:
        response = logged_in_client.get(
            f"/groups/{group_id}/partials/changes", params={"after": revision}
        )
        assert response.headers["HX-Trigger"] == "expenses-changed"
        return response.text

    def revision() -> int:
        db_session.expire_all()
        return service.get_group(db_session, lead.id, group_id).last_revision

    start = revision()
    expense = expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 60_000))
    address = f"/groups/{group_id}/expenses/{expense.id}"
    line = changes_after(start)
    assert "đã thêm hóa đơn Ăn lẩu, 60.000 ₫" in line
    assert f'href="{address}"' in line and 'class="slip"' not in line
    page = logged_in_client.get(address, headers={"HX-Request": "true"}).text
    assert (
        'class="slip"' in page and f"Tính tiền với {lan.shown_name}" in page and "<html" not in page
    )

    settled = revision()
    payment = debts.settle(db_session, lead, group_id, lead.id, lan.id, vnd(30_000))
    assert f"{address}" not in changes_after(settled)
    page = logged_in_client.get(f"/groups/{group_id}/expenses/{payment.id}").text
    assert "Hoàn tác" in page

    undone = revision()
    logged_in_client.post(f"/groups/{group_id}/expenses/{payment.id}/delete")
    page = changes_after(undone)
    assert f"Bạn đã hoàn tác lần trả 30.000 ₫ với {lan.shown_name}" in page
    assert f"/expenses/{payment.id}" not in page  # dòng "đã trả lại" cũ không còn đường dẫn

    deleted = revision()
    expenses.delete_expense(db_session, lan.id, group_id, expense.id)
    assert address not in changes_after(deleted)
    assert logged_in_client.get(address).status_code == 404


def test_bills_stay_pinned_until_the_viewer_has_nothing_left_to_do(
    logged_in_client, db_session, lead, group_id, lan, minh
):
    lunch = expenses.record_expense(db_session, lan, group_id, draft([lead, lan], 60_000))
    taxi = expenses.record_expense(db_session, lead, group_id, draft([lead, minh], 40_000))
    expenses.record_expense(db_session, lead, group_id, draft([lead], description="Một mình"))
    assert pinned(db_session, lead, group_id) == [lunch.id, taxi.id]  # của mình trả đứng trước
    assert pinned(db_session, lan, group_id) == [lunch.id]
    assert pinned(db_session, minh, group_id) == [taxi.id]
    page = logged_in_client.get(f"/groups/{group_id}").text
    assert "Phần của bạn 30.000 ₫" in page and "1 người chưa trả đủ" in page

    payment = debts.settle(db_session, lead, group_id, lead.id, lan.id, vnd(30_000))
    assert pinned(db_session, lead, group_id) == [taxi.id]
    assert pinned(db_session, lan, group_id) == []
    expenses.delete_expense(db_session, lan.id, group_id, payment.id)
    assert pinned(db_session, lead, group_id) == [lunch.id, taxi.id]


def test_only_expense_activity_refreshes_the_debts(logged_in_client, db_session, group_id, lan):
    before_message = service.get_group(db_session, lan.id, group_id).last_revision
    service.send_message(db_session, lan.id, group_id, "Tối nay ăn gì?")
    response = logged_in_client.get(
        f"/groups/{group_id}/partials/changes", params={"after": before_message}
    )
    assert response.status_code == 200 and "HX-Trigger" not in response.headers

"""Người nhận xác nhận số thực nhận của một lần trả nợ (ADR-0053)."""

import pytest
from alembic import command
from sqlalchemy import text

from stoa_keep.core.db import get_engine
from stoa_keep.core.money import Money
from stoa_keep.modules.groups import debts, expense_router, receipts, service
from stoa_keep.modules.groups import expense_service as expenses


@pytest.fixture
def viet(logged_in_client):
    """Người đã trả trước, đang đăng nhập trong các test qua trang web."""
    return logged_in_client.user


@pytest.fixture
def lan(make_user):
    return make_user("lan@example.com")


@pytest.fixture
def group_id(db_session, viet, lan) -> int:
    group_id = service.create_group(db_session, viet.id, "Nhà mình").id
    service.add_members(db_session, viet.id, group_id, [lan.id], None)
    return group_id


@pytest.fixture
def bill(db_session, viet, lan, group_id):
    """Lan nợ Việt 100.000 cho hóa đơn này."""
    draft = expenses.SharedExpenseDraft(vnd(200_000), "Ăn lẩu", frozenset({viet.id, lan.id}))
    return expenses.record_expense(db_session, viet, group_id, draft)


@pytest.fixture
def payment_id(db_session, viet, lan, group_id, bill) -> int:
    """Lan báo đã chuyển đủ 100.000."""
    return debts.settle(db_session, lan, group_id, lan.id, viet.id, vnd(100_000)).id


def vnd(amount_minor: int) -> Money:
    return Money(amount_minor, "VND")


def owed(db_session, user, group_id) -> list[int]:
    return [debt.to_pay.amount_minor for debt in debts.list_debts(db_session, user.id, group_id)]


def waiting(db_session, user, group_id) -> list[int]:
    return [
        payment.id for payment in receipts.list_unconfirmed_receipts(db_session, user.id, group_id)
    ]


def is_paid(db_session, user, group_id, bill) -> bool:
    return expenses.get_bill(db_session, user.id, group_id, bill.id).is_fully_paid


def test_full_receipt_is_confirmed_once(db_session, viet, lan, group_id, bill, payment_id):
    assert waiting(db_session, viet, group_id) == [payment_id]
    assert waiting(db_session, lan, group_id) == []
    receipts.confirm_receipt(db_session, viet, group_id, payment_id, None)
    assert waiting(db_session, viet, group_id) == []
    assert owed(db_session, lan, group_id) == []
    assert is_paid(db_session, viet, group_id, bill)
    with pytest.raises(receipts.ReceiptError):
        receipts.confirm_receipt(db_session, viet, group_id, payment_id, vnd(1_000))


def test_missing_amount_stays_owed_until_it_is_paid(
    db_session, viet, lan, group_id, bill, payment_id
):
    receipts.confirm_receipt(db_session, viet, group_id, payment_id, vnd(70_000))
    assert owed(db_session, lan, group_id) == [30_000]
    assert not is_paid(db_session, viet, group_id, bill)
    debts.settle(db_session, lan, group_id, lan.id, viet.id, vnd(30_000))
    assert owed(db_session, lan, group_id) == []
    assert is_paid(db_session, viet, group_id, bill)


def test_extra_amount_is_owed_back(db_session, viet, lan, group_id, bill, payment_id):
    receipts.confirm_receipt(db_session, viet, group_id, payment_id, vnd(120_000))
    assert owed(db_session, viet, group_id) == [20_000]
    assert is_paid(db_session, viet, group_id, bill)


def test_missing_amount_reopens_both_directions_of_an_offset_payment(
    db_session, viet, lan, group_id, bill
):
    draft = expenses.SharedExpenseDraft(vnd(80_000), "Cà phê", frozenset({viet.id, lan.id}))
    expenses.record_expense(db_session, lan, group_id, draft)
    payment = debts.settle(db_session, lan, group_id, lan.id, viet.id, vnd(60_000))
    receipts.confirm_receipt(db_session, viet, group_id, payment.id, vnd(50_000))
    assert owed(db_session, lan, group_id) == [10_000]


def test_partial_payment_can_be_corrected(db_session, viet, lan, group_id, bill):
    payment = debts.settle(
        db_session, lan, group_id, lan.id, viet.id, vnd(100_000), part=vnd(60_000)
    )
    receipts.confirm_receipt(db_session, viet, group_id, payment.id, vnd(50_000))
    assert owed(db_session, lan, group_id) == [50_000]


def test_only_the_receiver_can_confirm(db_session, viet, lan, group_id, payment_id, make_user):
    minh = make_user("minh@example.com")
    service.add_members(db_session, viet.id, group_id, [minh.id], None)
    for user in (lan, minh):
        with pytest.raises(receipts.ReceiptError):
            receipts.confirm_receipt(db_session, user, group_id, payment_id, None)
    with pytest.raises(service.GroupNotFoundError):
        receipts.confirm_receipt(
            db_session, make_user("ngoai@example.com"), group_id, payment_id, None
        )
    assert owed(db_session, lan, group_id) == []


def test_payment_recorded_by_the_receiver_needs_no_confirmation(
    db_session, viet, lan, group_id, bill
):
    debts.settle(db_session, viet, group_id, lan.id, viet.id, vnd(100_000))
    assert waiting(db_session, viet, group_id) == []


@pytest.mark.parametrize("amount_minor", [0, -5_000, 1_000_000_001])
def test_unreasonable_amount_changes_nothing(
    db_session, viet, lan, group_id, payment_id, amount_minor
):
    with pytest.raises(receipts.ReceiptError):
        receipts.confirm_receipt(db_session, viet, group_id, payment_id, vnd(amount_minor))
    assert waiting(db_session, viet, group_id) == [payment_id]
    assert owed(db_session, lan, group_id) == []


def test_undoing_a_corrected_payment_brings_back_the_whole_debt(
    db_session, viet, lan, group_id, payment_id
):
    receipts.confirm_receipt(db_session, viet, group_id, payment_id, vnd(70_000))
    expenses.delete_expense(db_session, viet.id, group_id, payment_id)
    assert owed(db_session, lan, group_id) == [100_000]


def test_receiver_types_a_smaller_amount_on_the_page(
    logged_in_client, db_session, lan, group_id, payment_id, monkeypatch
):
    pushes = []
    monkeypatch.setattr(expense_router, "send_push", lambda *arguments: pushes.append(arguments))
    url = f"/groups/{group_id}/expenses"
    assert "lan báo đã chuyển cho bạn" in logged_in_client.get(url).text
    assert "Đã nhận đủ 100.000 ₫" in logged_in_client.get(f"{url}/{payment_id}").text

    page = logged_in_client.post(f"{url}/{payment_id}/receipt", data={"amount": "nhiều"})
    assert page.status_code == 400
    assert "Viết số tiền như" in page.text and 'value="nhiều"' in page.text
    assert pushes == []

    page = logged_in_client.post(f"{url}/{payment_id}/receipt", data={"amount": "70k"}).text
    assert "báo đã chuyển cho bạn" not in page and "30.000 ₫" in page
    [(recipient_ids, push)] = pushes
    assert recipient_ids == [lan.id]
    assert push.body.endswith("chỉ xác nhận đã nhận 70.000 ₫ từ bạn")
    conversation = logged_in_client.get(f"/groups/{group_id}").text
    assert "Bạn đã nhận 70.000 ₫ thay vì 100.000 ₫ từ lan" in conversation


def test_full_receipt_from_the_dialog_is_quiet(logged_in_client, group_id, payment_id, monkeypatch):
    pushes = []
    monkeypatch.setattr(expense_router, "send_push", lambda *arguments: pushes.append(arguments))
    url = f"/groups/{group_id}/expenses/{payment_id}"
    headers = {"HX-Request": "true"}
    response = logged_in_client.post(f"{url}/receipt", data={"is_full": "true"}, headers=headers)
    assert (response.status_code, pushes) == (204, [])
    assert "Đã nhận đủ" not in logged_in_client.get(url, headers=headers).text
    # Bấm lần nữa từ một trang mở từ trước
    response = logged_in_client.post(f"{url}/receipt", data={"is_full": "true"}, headers=headers)
    assert response.status_code == 400 and "không còn chờ" in response.text


def test_payments_from_before_the_upgrade_are_not_asked_about(
    alembic_config, migrated_database, db_session, viet, lan, group_id, payment_id
):
    viet_id, lan_id = viet.id, lan.id
    db_session.close()
    command.downgrade(alembic_config, "0047")
    command.upgrade(alembic_config, "head")
    assert receipts.list_unconfirmed_receipts(db_session, viet_id, group_id) == []
    assert debts.list_debts(db_session, lan_id, group_id) == []
    with get_engine().connect() as connection:
        bills_marked = connection.execute(
            text(
                "SELECT count(*) FROM group_expense"
                " WHERE NOT is_settlement AND received_confirmed_at IS NOT NULL"
            )
        ).scalar_one()
    assert bills_marked == 0

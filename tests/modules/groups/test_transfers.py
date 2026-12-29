"""Mã QR và tài khoản của người nhận chỉ hiện cho người đang phải trả (ADR-0049)."""

import pytest

from stoa_keep.core.bank_accounts import save_bank_account
from stoa_keep.core.money import Money
from stoa_keep.modules.groups import debts, service
from stoa_keep.modules.groups import expense_service as expenses
from stoa_keep.modules.groups.transfers import get_transfer_details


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


def record(db_session, group_id, payer, participants) -> None:
    draft = expenses.SharedExpenseDraft(
        Money(90_000, "VND"), "Ăn lẩu", frozenset(person.id for person in participants)
    )
    expenses.record_expense(db_session, payer, group_id, draft)


def test_payer_sees_the_receivers_account_until_the_debt_is_paid(
    logged_in_client, db_session, lead, lan, group_id
):
    lead.display_name = "Đỗ Việt"
    save_bank_account(db_session, lan, "VCB", "0123456789", "Hoàng Lan")
    address = f"/groups/{group_id}/debts/{lan.id}"
    assert "0123456789" not in logged_in_client.get(address).text  # chưa nợ gì

    record(db_session, group_id, lan, [lead, lan])
    page = logged_in_client.get(address).text
    assert "Vietcombank" in page and "HOANG LAN" in page
    assert 'src="data:image/png;base64,' in page
    assert "ba=0123456789%40vcb&amp;am=45000&amp;tn=Do+Viet+tra+tien" in page

    payment = {"payer": lead.id, "receiver": lan.id, "amount_minor": 45_000}
    logged_in_client.post(f"/groups/{group_id}/settlements", data=payment)
    assert "0123456789" not in logged_in_client.get(address).text


def test_qr_code_carries_the_part_being_paid(logged_in_client, db_session, lead, lan, group_id):
    save_bank_account(db_session, lan, "VCB", "0123456789", "Hoàng Lan")
    record(db_session, group_id, lan, [lead, lan])
    address = f"/groups/{group_id}/debts/{lan.id}"
    page = logged_in_client.get(address, params={"part": "20k"}).text
    assert "am=20000&amp;" in page and "am=45000&amp;" not in page


def test_receiver_is_not_shown_the_debtors_account(
    logged_in_client, db_session, lead, lan, group_id
):
    save_bank_account(db_session, lan, "VCB", "0123456789", "Hoàng Lan")
    record(db_session, group_id, lead, [lead, lan])
    address = f"/groups/{group_id}/debts/{lan.id}"
    page = logged_in_client.get(address).text
    assert "0123456789" not in page
    assert "Thêm tài khoản nhận tiền" in page
    save_bank_account(db_session, lead, "MB", "99998888", "Việt")
    page = logged_in_client.get(address).text
    assert "Thêm tài khoản nhận tiền" not in page and "0123456789" not in page
    assert "99998888" in page and "Mã QR chuyển 45.000 ₫ cho bạn" in page
    assert "dl.vietqr.io" not in page


def test_payer_is_told_when_the_receiver_has_no_account(
    logged_in_client, db_session, lead, lan, group_id
):
    record(db_session, group_id, lan, [lead, lan])
    page = logged_in_client.get(f"/groups/{group_id}/debts/{lan.id}").text
    assert "chưa thêm tài khoản nhận tiền" in page and "Mình đã chuyển" in page


def test_partial_amount_is_put_in_the_qr(db_session, lead, lan, group_id):
    save_bank_account(db_session, lan, "VCB", "0123456789", "Hoàng Lan")
    record(db_session, group_id, lan, [lead, lan])
    [debt] = debts.list_debts(db_session, lead.id, group_id)
    amount = Money(20_000, "VND")
    details = get_transfer_details(db_session, lead, debt, "https://stoa.test/", amount)
    assert details.transfer.amount == amount and "am=20000&" in details.app_links[0].url


def test_long_name_still_fits_in_the_transfer_message(
    logged_in_client, db_session, lead, lan, group_id
):
    lead.display_name = "Công Tằng Tôn Nữ Hoàng Anh"
    save_bank_account(db_session, lan, "VCB", "0123456789", "Hoàng Lan")
    record(db_session, group_id, lan, [lead, lan])
    page = logged_in_client.get(f"/groups/{group_id}/debts/{lan.id}").text
    assert "tn=Cong+Tang+Ton+Nu+tra+tien" in page

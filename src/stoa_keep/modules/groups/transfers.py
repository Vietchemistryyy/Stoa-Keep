"""Phần chuyển khoản của tấm trả tiền: tài khoản người nhận, mã QR, link mở app ngân hàng."""

import re
from dataclasses import dataclass

from sqlmodel import Session

from stoa_keep.core.bank_accounts import get_bank_account
from stoa_keep.core.money import Money
from stoa_keep.core.people import without_accents
from stoa_keep.core.users import User
from stoa_keep.core.vietqr import BankAppLink, BankTransfer, bank_app_links, vietqr_image
from stoa_keep.modules.groups.debts import Debt


@dataclass(frozen=True)
class TransferDetails:
    transfer: BankTransfer
    holder_name: str
    qr_image: str
    app_links: list[BankAppLink]


def _transfer_message(payer: User) -> str:
    """Ngân hàng chỉ nhận chữ không dấu, và mã QR chỉ có chỗ cho 25 ký tự."""
    name = " ".join(re.sub(r"[^a-z0-9]+", " ", without_accents(payer.shown_name)).split())
    return f"{name[:16].title()} tra tien".strip()


def get_transfer_details(
    session: Session,
    payer: User,
    debt: Debt | None,
    return_url: str,
    *,
    amount: Money | None = None,
) -> TransferDetails | None:
    """`debt` phải là khoản nợ của chính `payer`. Chỉ người đang phải trả mới xem được tài khoản của
    người nhận; hết nợ thì không xem được nữa."""
    if debt is None or debt.to_pay.amount_minor <= 0:
        return None
    account = get_bank_account(session, debt.user_id)
    if account is None:
        return None
    transfer = BankTransfer(
        account.bank, account.account_number, amount or debt.to_pay, _transfer_message(payer)
    )
    return TransferDetails(
        transfer, account.holder_name, vietqr_image(transfer), bank_app_links(transfer, return_url)
    )

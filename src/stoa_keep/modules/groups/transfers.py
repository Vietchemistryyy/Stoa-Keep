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
    """`is_to_viewer`: người xem là bên nhận, mã này để đưa cho người nợ quét."""

    is_to_viewer: bool
    transfer: BankTransfer
    holder_name: str
    qr_image: str
    app_links: list[BankAppLink]


def _transfer_message(payer_name: str) -> str:
    """Ngân hàng chỉ nhận chữ không dấu, và mã QR chỉ có chỗ cho 25 ký tự."""
    name = " ".join(re.sub(r"[^a-z0-9]+", " ", without_accents(payer_name)).split())
    return f"{name[:16].title()} tra tien".strip()


def get_transfer_details(
    session: Session,
    viewer: User,
    debt: Debt | None,
    return_url: str,
    amount: Money | None = None,
) -> TransferDetails | None:
    """`debt` phải là khoản qua lại của chính `viewer`. Luôn là tài khoản của bên được nhận, nên chỉ
    người đang phải trả mới xem được tài khoản của người khác; hết nợ thì không xem được nữa.

    `amount` là số sẽ chuyển, bỏ trống thì là toàn bộ số còn nợ. Người gọi phải kiểm tra trước.
    """
    if debt is None or debt.to_pay.amount_minor == 0:
        return None
    is_to_viewer = debt.to_pay.amount_minor < 0
    account = get_bank_account(session, viewer.id if is_to_viewer else debt.user_id)
    if account is None:
        return None
    transfer = BankTransfer(
        account.bank,
        account.account_number,
        amount or (-debt.to_pay if is_to_viewer else debt.to_pay),
        _transfer_message(debt.name if is_to_viewer else viewer.shown_name),
    )
    return TransferDetails(
        is_to_viewer,
        transfer,
        account.holder_name,
        vietqr_image(transfer),
        [] if is_to_viewer else bank_app_links(transfer, return_url),
    )

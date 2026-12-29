"""Tài khoản ngân hàng để người khác trả tiền cho mình (ADR-0049).

Mỗi người có nhiều nhất một tài khoản. Module nào cho người khác xem thì tự kiểm tra người đó
đang nợ tiền.
"""

import re
from dataclasses import dataclass

from sqlalchemy import Column, ForeignKey, String
from sqlmodel import Field, Session

from stoa_keep.core.banks import BANKS, Bank
from stoa_keep.core.db import BigIntegerId, TimestampedModel
from stoa_keep.core.encryption import EncryptedText
from stoa_keep.core.people import without_accents
from stoa_keep.core.users import User, UserError
from stoa_keep.core.vietqr import BankTransfer, vietqr_image


class UserBankAccount(TimestampedModel, table=True):
    """Tách khỏi bảng `user` vì bảng đó được đọc ở mọi request."""

    __tablename__ = "user_bank_account"

    user_id: int = Field(
        sa_column=Column(
            BigIntegerId,
            ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        )
    )
    bank_code: str = Field(nullable=False, sa_type=String(20))
    account_number: str = Field(nullable=False, sa_type=EncryptedText)
    holder_name: str = Field(nullable=False, sa_type=EncryptedText)

    @property
    def bank(self) -> Bank:
        return BANKS[self.bank_code]


@dataclass(frozen=True)
class BankAccountInput:
    """Tài khoản đang có trong form: đã lưu, hoặc vừa gõ mà chưa hợp lệ."""

    bank_code: str = ""
    account_number: str = ""
    holder_name: str = ""


@dataclass(frozen=True)
class AccountQr:
    """Mã QR của một tài khoản, chưa có số tiền."""

    bank_name: str
    account_number: str
    image: str


class InvalidBankAccountError(UserError):
    """`messages` ghép tên ô với lỗi của ô đó, để người dùng thấy mọi lỗi trong một lần gửi."""

    def __init__(self, messages: dict[str, str]) -> None:
        super().__init__(". ".join(messages.values()))
        self.messages = messages


def _is_account_number(text: str) -> bool:
    """Tối đa 19 ký tự theo chuẩn VietQR. Nhiều ngân hàng cho đặt số tài khoản
    bằng chữ."""
    return re.fullmatch(r"[0-9A-Za-z]{4,19}", text) is not None


def _clean_account_number(text: str) -> str:
    return re.sub(r"[\s.-]", "", text)


def make_account_qr(account: BankAccountInput) -> AccountQr | None:
    """Mã của tài khoản đang gõ, kể cả chưa lưu. None khi chưa đủ ngân hàng và số tài khoản."""
    bank = BANKS.get(account.bank_code)
    account_number = _clean_account_number(account.account_number)
    if bank is None or not _is_account_number(account_number):
        return None
    return AccountQr(bank.name, account_number, vietqr_image(BankTransfer(bank, account_number)))


def save_bank_account(
    session: Session, user: User, bank_code: str, account_number: str, holder_name: str
) -> None:
    """Thêm hoặc thay tài khoản. Tên chủ được đổi thành chữ in hoa không dấu như ngân hàng hiện."""
    account_number = _clean_account_number(account_number)
    holder_name = " ".join(without_accents(holder_name.replace("\0", " ")).upper().split())
    messages: dict[str, str] = {}
    if bank_code not in BANKS:
        messages["bank_code"] = "Hãy chọn ngân hàng"
    if not _is_account_number(account_number):
        messages["account_number"] = "Số tài khoản gồm 4 đến 19 chữ số hoặc chữ cái không dấu"
    if not 1 <= len(holder_name) <= 50:
        messages["holder_name"] = "Viết tên chủ tài khoản, tối đa 50 ký tự"
    if messages:
        raise InvalidBankAccountError(messages)
    session.merge(
        UserBankAccount(
            user_id=user.id,
            bank_code=bank_code,
            account_number=account_number,
            holder_name=holder_name,
        )
    )
    session.commit()


def delete_bank_account(session: Session, user: User) -> None:
    account = session.get(UserBankAccount, user.id)
    if account is not None:
        session.delete(account)
        session.commit()


def get_bank_account(session: Session, user_id: int) -> UserBankAccount | None:
    """None cả khi không giải mã được, để không ai chuyển tiền theo một số sai."""
    account = session.get(UserBankAccount, user_id)
    if account is None or not _is_account_number(account.account_number):
        return None
    return account


def get_bank_account_input(session: Session, user_id: int) -> BankAccountInput:
    account = get_bank_account(session, user_id)
    if account is None:
        return BankAccountInput()
    return BankAccountInput(account.bank_code, account.account_number, account.holder_name)

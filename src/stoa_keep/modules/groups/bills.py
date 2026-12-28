"""Hóa đơn của nhóm để hiện trong cuộc trò chuyện và trong danh sách, và cách chia tiền (ADR-0047).

Chỉ đọc database và không kiểm tra người xem có ở trong nhóm không: nơi gọi đã kiểm tra.
"""

from collections import defaultdict
from collections.abc import Collection, Mapping
from dataclasses import dataclass
from datetime import date
from typing import Literal

from sqlmodel import Session, col, select

from stoa_keep.core.money import Money, sum_money
from stoa_keep.core.users import User
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare, GroupMembership

# Khoản ghi trước #261 có thể còn lưu "exact": tiền từng người cộng lại đúng bằng số đã trả. Đó là
# trường hợp riêng của "items" không có phần chênh, nên đọc ra như nhau
type SplitMethod = Literal["even", "items"]


def split_evenly(amount: Money, participant_ids: list[int]) -> dict[int, int]:
    """Chia đều bằng số nguyên. Phần lẻ thì mấy người đầu mỗi người thêm một đơn vị nhỏ nhất,
    nên tổng các phần luôn đúng bằng số tiền."""
    share, remainder = divmod(amount.amount_minor, len(participant_ids))
    return {
        participant_id: share + (1 if position < remainder else 0)
        for position, participant_id in enumerate(participant_ids)
    }


def split_by_items(amount: Money, items: Mapping[int, int]) -> dict[int, int]:
    """Chia số thực trả theo tỉ lệ tiền món, nên phần giảm giá hay phụ thu cũng theo tỉ lệ đó.

    Đồng lẻ còn lại về người bị làm tròn xuống nhiều nhất, nên tổng luôn đúng bằng số tiền.
    """
    item_total = sum(items.values())
    parts = {
        person_id: divmod(amount.amount_minor * item, item_total)
        for person_id, item in items.items()
    }
    shares = {person_id: share for person_id, (share, _) in parts.items()}
    by_remainder = sorted(parts, key=lambda person_id: -parts[person_id][1])
    for person_id in by_remainder[: amount.amount_minor - sum(shares.values())]:
        shares[person_id] += 1
    return shares


@dataclass(frozen=True)
class BillShare:
    user_id: int
    name: str
    amount: Money
    item: Money  # tiền món trước khi giảm giá; không có phần chênh thì bằng `amount`
    is_paid: bool


@dataclass(frozen=True)
class Bill:
    """Một khoản chi chung nhìn từ một người xem, hoặc một lần trả nợ khi `is_settlement`."""

    id: int
    viewer_id: int
    description: str
    amount: Money
    payer_id: int
    payer_name: str
    spent_on: date
    split_method: SplitMethod
    is_settlement: bool
    is_netted_in_group: bool  # ghi trước ADR-0047: không theo dõi được ai đã trả
    can_change: bool
    own_share: BillShare | None  # None: người xem không có phần trong hóa đơn
    shares: list[BillShare]

    @property
    def debtor_shares(self) -> list[BillShare]:
        """Phần của những người phải trả lại cho người trả tiền."""
        return [share for share in self.shares if share.user_id != self.payer_id]

    @property
    def paid_count(self) -> int:
        return sum(share.is_paid for share in self.debtor_shares)

    @property
    def waiting_amount(self) -> Money:
        return sum_money(
            [share.amount for share in self.debtor_shares if not share.is_paid],
            self.amount.currency,
        )

    @property
    def is_fully_paid(self) -> bool:
        return (
            not self.is_netted_in_group
            and bool(self.debtor_shares)
            and self.paid_count == len(self.debtor_shares)
        )

    @property
    def item_total(self) -> Money:
        return sum_money([share.item for share in self.shares], self.amount.currency)


def find_lead_id(session: Session, group_id: int) -> int | None:
    """Trưởng nhóm; chưa trao vai trò cho ai thì là người vào sớm nhất (ADR-0030)."""
    return session.exec(
        select(GroupMembership.user_id)
        .where(GroupMembership.group_id == group_id)
        .order_by(col(GroupMembership.is_lead).desc(), col(GroupMembership.id))
        .limit(1)
    ).first()


def _list_shares(
    session: Session, expenses: Collection[GroupExpense]
) -> dict[int, list[BillShare]]:
    currencies = {expense.id: expense.currency for expense in expenses}
    rows = session.exec(
        select(GroupExpenseShare, User)
        .join(User, col(User.id) == col(GroupExpenseShare.user_id))
        .where(col(GroupExpenseShare.expense_id).in_(currencies))
        .order_by(col(GroupExpenseShare.id))
    ).all()
    shares: defaultdict[int, list[BillShare]] = defaultdict(list)
    for share, person in rows:
        currency = currencies[share.expense_id]
        shares[share.expense_id].append(
            BillShare(
                user_id=person.id,
                name=person.shown_name,
                amount=Money(share.amount_minor, currency),
                item=Money(
                    share.amount_minor if share.item_minor is None else share.item_minor, currency
                ),
                # Phần 0 đồng, ví dụ chia 2 đồng cho 3 người, thì không có gì để trả
                is_paid=share.settled_at is not None or share.amount_minor == 0,
            )
        )
    return shares


def list_bills(
    session: Session, viewer_id: int, group_id: int, expense_ids: Collection[int]
) -> dict[int, Bill]:
    """Hóa đơn theo id; khoản đã xóa hoặc của nhóm khác thì không có trong kết quả."""
    if not expense_ids:
        return {}
    rows = session.exec(
        select(GroupExpense, User)
        .join(User, col(User.id) == col(GroupExpense.user_id))
        .where(col(GroupExpense.id).in_(expense_ids), GroupExpense.group_id == group_id)
    ).all()
    shares = _list_shares(session, [expense for expense, _ in rows])
    is_lead = find_lead_id(session, group_id) == viewer_id
    return {
        expense.id: Bill(
            id=expense.id,
            viewer_id=viewer_id,
            description=expense.description,
            amount=Money(expense.amount_minor, expense.currency),
            payer_id=payer.id,
            payer_name=payer.shown_name,
            spent_on=expense.spent_on,
            split_method="even" if expense.split_method == "even" else "items",
            is_settlement=expense.is_settlement,
            is_netted_in_group=expense.is_netted_in_group,
            can_change=is_lead or viewer_id in (expense.user_id, expense.recorded_by),
            own_share=next(
                (share for share in shares[expense.id] if share.user_id == viewer_id), None
            ),
            shares=shares[expense.id],
        )
        for expense, payer in rows
    }

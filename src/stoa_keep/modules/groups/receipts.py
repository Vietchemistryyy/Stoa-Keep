"""Người nhận xác nhận số tiền thật sự nhận được của một lần trả nợ (ADR-0053).

App không nối với ngân hàng, nên chỉ người nhận biết tiền đã về bao nhiêu.
"""

from datetime import datetime

from sqlmodel import Session, col, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.money import Money
from stoa_keep.core.users import User
from stoa_keep.modules.groups.activity import record_activity
from stoa_keep.modules.groups.bills import Bill, list_bills
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare
from stoa_keep.modules.groups.service import GroupError, get_group


class ReceiptError(GroupError):
    """Số tiền nhập chưa hợp lệ, hoặc lần trả không còn chờ xác nhận."""


def list_unconfirmed_receipts(session: Session, user_id: int, group_id: int) -> list[Bill]:
    """Những lần người khác báo đã trả user này mà họ chưa xác nhận, báo trước đứng trước."""
    get_group(session, user_id, group_id)
    settlement_ids = session.exec(
        select(GroupExpense.id)
        .join(GroupExpenseShare, col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
        .where(
            GroupExpense.group_id == group_id,
            col(GroupExpense.is_settlement).is_(True),
            col(GroupExpense.received_confirmed_at).is_(None),
            GroupExpenseShare.user_id == user_id,
        )
        .order_by(col(GroupExpense.id))
    ).all()
    bills = list_bills(session, user_id, group_id, settlement_ids)
    return [bills[settlement_id] for settlement_id in settlement_ids]


def confirm_receipt(
    session: Session,
    receiver: User,
    group_id: int,
    settlement_id: int,
    received: Money | None,
    now: datetime | None = None,
) -> GroupExpense:
    """Chốt một lần trả theo số thực nhận; None là nhận đủ như người trả đã báo.

    Nhận thiếu thì các hóa đơn của lần trả mở lại. Số nợ cộng từ phần chia nên tự còn đúng phần
    thiếu, còn số đã nhận hiện thành "phần đã trả". Nhận dư thì phần dư được trừ vào lần sau.
    """
    group = get_group(session, receiver.id, group_id, for_update=True)
    row = session.exec(
        select(GroupExpense, GroupExpenseShare)
        .join(GroupExpenseShare, col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
        .where(
            GroupExpense.id == settlement_id,
            GroupExpense.group_id == group_id,
            col(GroupExpense.is_settlement).is_(True),
            col(GroupExpense.received_confirmed_at).is_(None),
            GroupExpenseShare.user_id == receiver.id,
        )
    ).first()
    if row is None:
        raise ReceiptError("Lần trả này không còn chờ bạn xác nhận")
    settlement, received_share = row
    reported = Money(settlement.amount_minor, settlement.currency)
    if received is not None and received != reported:
        if not 0 < received.amount_minor <= 1_000_000_000:
            raise ReceiptError("Số tiền phải lớn hơn 0 và tối đa 1 tỷ đồng")
        if received.amount_minor < reported.amount_minor:
            _reopen_paid_shares(session, settlement_id)
        settlement.amount_minor = received_share.amount_minor = received.amount_minor
        record_activity(
            session,
            group,
            receiver.id,
            "payment_corrected",
            people_ids=[settlement.user_id],
            detail=f"{received} thay vì {reported}",
            expense_id=settlement.id,
            now=now,
        )
    settlement.received_confirmed_at = now or utc_now()
    session.add_all([settlement, received_share])
    session.commit()
    session.refresh(settlement)
    return settlement


def _reopen_paid_shares(session: Session, settlement_id: int) -> None:
    for share in session.exec(
        select(GroupExpenseShare).where(GroupExpenseShare.settlement_id == settlement_id)
    ).all():
        share.settled_at = share.settlement_id = None
        session.add(share)

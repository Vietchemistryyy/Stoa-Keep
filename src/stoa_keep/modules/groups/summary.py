"""Số chung của nhóm trên màn chi tiêu: tháng này chi bao nhiêu, bữa sau tới lượt ai trả."""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date

from sqlmodel import Session, col, func, select

from stoa_keep.core.money import Money
from stoa_keep.modules.groups.bills import Bill, list_bills
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare
from stoa_keep.modules.groups.service import GroupMember, get_group, list_members


@dataclass(frozen=True)
class NextPayer:
    """Người trả trước ít nhất so với phần của mình."""

    member: GroupMember
    paid: Money  # đã trả trước cho nhóm
    own_share: Money  # phần của người này trong mọi hóa đơn


@dataclass(frozen=True)
class GroupSummary:
    month_total: Money
    month_bill_count: int
    next_payer: NextPayer | None  # None: chưa đủ hóa đơn để so
    latest_bill: Bill | None


def _next_payer(session: Session, group_id: int, members: list[GroupMember]) -> NextPayer | None:
    is_bill = (
        GroupExpense.group_id == group_id,
        col(GroupExpense.is_settlement).is_(False),
    )
    # Postgres cộng bigint ra Decimal
    paid = {
        user_id: int(total)
        for user_id, total in session.exec(
            select(GroupExpense.user_id, func.sum(col(GroupExpense.amount_minor)))
            .where(*is_bill)
            .group_by(col(GroupExpense.user_id))
        ).all()
    }
    shares = {
        user_id: int(total)
        for user_id, total in session.exec(
            select(GroupExpenseShare.user_id, func.sum(col(GroupExpenseShare.amount_minor)))
            .join(GroupExpense, col(GroupExpense.id) == col(GroupExpenseShare.expense_id))
            .where(*is_bill)
            .group_by(col(GroupExpenseShare.user_id))
        ).all()
    }
    balances: defaultdict[int, int] = defaultdict(int)
    for member in members:
        if member.user_id in shares:
            balances[member.user_id] = paid.get(member.user_id, 0) - shares[member.user_id]
    if len(balances) < 2 or min(balances.values()) >= 0:
        return None
    next_id = min(balances, key=lambda user_id: (balances[user_id], user_id))
    return NextPayer(
        next(member for member in members if member.user_id == next_id),
        Money(paid.get(next_id, 0), "VND"),
        Money(shares[next_id], "VND"),
    )


def list_recent_names(session: Session, user_id: int, group_id: int) -> list[str]:
    """Bốn tên hóa đơn dùng gần đây, để bấm thay vì gõ."""
    get_group(session, user_id, group_id)
    names = session.exec(
        select(GroupExpense.description)
        .where(GroupExpense.group_id == group_id, col(GroupExpense.is_settlement).is_(False))
        .order_by(col(GroupExpense.id).desc())
        .limit(30)
    ).all()
    by_key: dict[str, str] = {}
    for name in names:
        if len(name) <= 24:
            by_key.setdefault(name.casefold(), name)
    return list(by_key.values())[:4]


def get_group_summary(session: Session, user_id: int, group_id: int, today: date) -> GroupSummary:
    members = list_members(session, user_id, group_id)
    month_start = today.replace(day=1)
    total, count = session.exec(
        select(func.sum(col(GroupExpense.amount_minor)), func.count()).where(
            GroupExpense.group_id == group_id,
            col(GroupExpense.is_settlement).is_(False),
            col(GroupExpense.spent_on) >= month_start,
        )
    ).one()
    latest_id = session.exec(
        select(GroupExpense.id)
        .where(GroupExpense.group_id == group_id, col(GroupExpense.is_settlement).is_(False))
        .order_by(col(GroupExpense.id).desc())
        .limit(1)
    ).first()
    return GroupSummary(
        month_total=Money(int(total or 0), "VND"),
        month_bill_count=count,
        next_payer=_next_payer(session, group_id, members),
        latest_bill=list_bills(session, user_id, group_id, [latest_id])[latest_id]
        if latest_id
        else None,
    )

"""Nhắc những người đang nợ mình trong nhóm. Lời nhắc chỉ tới người nợ, không lên chat.

Mỗi người nhắc được một lần mỗi ngày trong một nhóm, để nút này không thành chỗ làm phiền.
"""

from collections.abc import Iterable
from datetime import datetime, timedelta

from sqlmodel import Session, col, select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.users import User
from stoa_keep.modules.groups.debts import Debt, list_debts
from stoa_keep.modules.groups.models import GroupMembership
from stoa_keep.modules.groups.service import get_group


def can_remind(session: Session, user_id: int, group_id: int, now: datetime | None = None) -> bool:
    reminded_at = session.exec(
        select(GroupMembership.debts_reminded_at).where(
            GroupMembership.user_id == user_id, GroupMembership.group_id == group_id
        )
    ).first()
    return reminded_at is None or as_utc(reminded_at) <= (now or utc_now()) - timedelta(days=1)


def remind_debtors(
    session: Session, user: User, group_id: int, now: datetime | None = None
) -> list[Debt]:
    """Trả về những khoản vừa nhắc. Đã nhắc trong một ngày qua, hoặc không ai nợ, thì trống."""
    get_group(session, user.id, group_id, for_update=True)
    owed = [
        debt
        for debt in list_debts(session, user.id, group_id)
        if debt.to_pay.amount_minor < 0 and debt.is_member
    ]
    if not owed or not can_remind(session, user.id, group_id, now):
        session.rollback()  # nhả khóa nhóm
        return []
    membership = session.exec(
        select(GroupMembership).where(
            GroupMembership.user_id == user.id, GroupMembership.group_id == group_id
        )
    ).one()
    membership.debts_reminded_at = now or utc_now()
    session.add(membership)
    session.commit()
    return owed


def list_reminders(
    session: Session, group_id: int, debts: Iterable[Debt], now: datetime | None = None
) -> set[int]:
    """Trong số những người mình đang nợ, ai đã nhắc mình trong ba ngày qua. Hóa đơn ghi sau lời
    nhắc thì không tính là đã bị nhắc."""
    owing = {debt.user_id: debt for debt in debts if debt.to_pay.amount_minor > 0}
    rows = session.exec(
        select(GroupMembership.user_id, GroupMembership.debts_reminded_at).where(
            GroupMembership.group_id == group_id,
            col(GroupMembership.user_id).in_(owing),
            col(GroupMembership.debts_reminded_at) > (now or utc_now()) - timedelta(days=3),
        )
    ).all()
    return {
        user_id
        for user_id, reminded_at in rows
        if reminded_at
        and any(share.recorded_at <= as_utc(reminded_at) for share in owing[user_id].own_shares)
    }

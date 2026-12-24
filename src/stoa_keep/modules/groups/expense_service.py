"""Chi tiêu nhóm: ghi khoản chi chung, chia đều, tính ai trả ai (ADR-0018). Không biết gì về HTTP.

Như phần tin nhắn, mọi hàm nhận người đang thao tác và kiểm tra họ ở trong nhóm.
"""

from collections import defaultdict
from dataclasses import dataclass
from datetime import date, datetime

from sqlmodel import Session, col, func, select

from stoa_keep.core.money import Money
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.modules.groups.activity import record_activity
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare
from stoa_keep.modules.groups.service import (
    GroupError,
    GroupLeadRequiredError,
    get_group,
    list_members,
)


class GroupExpenseNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy khoản chi này")


class ExpenseNotRecordedError(GroupError):
    """Khoản chi chưa hợp lệ; `field` là ô cần sửa trong form."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


class SettlementOutdatedError(GroupError):
    def __init__(self) -> None:
        super().__init__("Số nợ vừa thay đổi. Hãy xem lại số mới bên dưới")


@dataclass(frozen=True)
class SharedExpenseDraft:
    amount: Money
    description: str
    payer_id: int
    participant_ids: frozenset[int]
    spent_on: date | None = None  # None: ngày logic hôm nay của người ghi


@dataclass(frozen=True)
class SharedExpenseView:
    id: int
    amount: Money
    description: str
    payer_name: str
    participant_names: list[str]
    own_share: Money | None  # None: người xem không tham gia khoản này
    spent_on: date
    is_settlement: bool
    can_delete: bool


@dataclass(frozen=True)
class SharedExpensePage:
    expenses: list[SharedExpenseView]  # ghi sau đứng trước
    has_older: bool


@dataclass(frozen=True)
class Balance:
    """`amount` dương là được nhận lại, âm là còn phải trả."""

    user_id: int
    name: str
    is_member: bool
    amount: Money


@dataclass(frozen=True)
class Transfer:
    payer: Balance
    receiver: Balance
    amount: Money


def split_evenly(amount: Money, participant_ids: list[int]) -> dict[int, int]:
    """Chia đều bằng số nguyên. Phần lẻ thì mấy người đầu mỗi người thêm một đơn vị nhỏ nhất,
    nên tổng các phần luôn đúng bằng số tiền."""
    share, remainder = divmod(amount.amount_minor, len(participant_ids))
    return {
        participant_id: share + (1 if position < remainder else 0)
        for position, participant_id in enumerate(participant_ids)
    }


def record_expense(
    session: Session,
    user: User,
    group_id: int,
    draft: SharedExpenseDraft,
    now: datetime | None = None,
) -> GroupExpense:
    """Thành viên nào cũng ghi được, kể cả ghi hộ khoản người khác trả."""
    group = get_group(session, user.id, group_id, for_update=True)
    member_ids = [member.user_id for member in list_members(session, user.id, group_id)]
    description = " ".join(draft.description.replace("\0", " ").split())
    if draft.amount.currency != "VND":
        raise ExpenseNotRecordedError("amount", "Chi tiêu nhóm mới chỉ dùng tiền đồng")
    if draft.amount.amount_minor > 1_000_000_000:
        raise ExpenseNotRecordedError("amount", "Mỗi khoản tối đa 1 tỷ đồng")
    if not description:
        raise ExpenseNotRecordedError("description", "Bạn chưa viết khoản này là gì")
    if len(description) > 200:
        raise ExpenseNotRecordedError("description", "Nội dung dài quá, tối đa 200 ký tự")
    if draft.payer_id not in member_ids:
        raise ExpenseNotRecordedError("payer", "Hãy chọn người trả đang ở trong nhóm")
    if not draft.participant_ids:
        raise ExpenseNotRecordedError("participants", "Hãy chọn ít nhất một người tham gia")
    if not draft.participant_ids <= set(member_ids):
        raise ExpenseNotRecordedError("participants", "Có người vừa rời nhóm. Hãy tải lại trang")
    spent_on = draft.spent_on or logical_today_for(user, now)
    if not has_day_started(user, spent_on, now):
        raise ExpenseNotRecordedError("spent_on", "Ngày phải là hôm nay hoặc đã qua")
    expense = GroupExpense(
        user_id=draft.payer_id,
        group_id=group_id,
        recorded_by=user.id,
        amount_minor=draft.amount.amount_minor,
        currency=draft.amount.currency,
        description=description,
        spent_on=spent_on,
    )
    shares = split_evenly(
        draft.amount, [user_id for user_id in member_ids if user_id in draft.participant_ids]
    )
    record_activity(session, group, user.id, "expense_added", detail=_expense_label(expense))
    return _save_expense(session, expense, shares)


def _expense_label(expense: GroupExpense) -> str:
    return f"{expense.description}, {Money(expense.amount_minor, expense.currency)}"


def _save_expense(session: Session, expense: GroupExpense, shares: dict[int, int]) -> GroupExpense:
    session.add(expense)
    session.flush()  # để có expense.id
    session.add_all(
        GroupExpenseShare(user_id=user_id, expense_id=expense.id, amount_minor=amount_minor)
        for user_id, amount_minor in shares.items()
    )
    session.commit()
    session.refresh(expense)
    return expense


def list_expenses(
    session: Session, user_id: int, group_id: int, before_id: int | None = None
) -> SharedExpensePage:
    """50 khoản ghi gần nhất, hoặc 50 khoản ghi trước khoản `before_id`."""
    is_lead = list_members(session, user_id, group_id)[0].user_id == user_id
    query = (
        select(GroupExpense, User)
        .join(User, col(User.id) == col(GroupExpense.user_id))
        .where(GroupExpense.group_id == group_id)
        .order_by(col(GroupExpense.id).desc())
        .limit(51)
    )
    if before_id is not None:
        query = query.where(col(GroupExpense.id) < before_id)
    rows = session.exec(query).all()
    share_rows = session.exec(
        select(GroupExpenseShare, User)
        .join(User, col(User.id) == col(GroupExpenseShare.user_id))
        .where(col(GroupExpenseShare.expense_id).in_([expense.id for expense, _ in rows[:50]]))
        .order_by(col(GroupExpenseShare.id))
    ).all()
    participants: defaultdict[int, list[str]] = defaultdict(list)
    own_shares: dict[int, int] = {}
    for share, participant in share_rows:
        participants[share.expense_id].append(participant.shown_name)
        if participant.id == user_id:
            own_shares[share.expense_id] = share.amount_minor
    return SharedExpensePage(
        expenses=[
            SharedExpenseView(
                id=expense.id,
                amount=Money(expense.amount_minor, expense.currency),
                description=expense.description,
                payer_name=payer.shown_name,
                participant_names=participants[expense.id],
                own_share=Money(own_shares[expense.id], expense.currency)
                if expense.id in own_shares
                else None,
                spent_on=expense.spent_on,
                is_settlement=expense.is_settlement,
                can_delete=is_lead or user_id in (expense.user_id, expense.recorded_by),
            )
            for expense, payer in rows[:50]
        ],
        has_older=len(rows) > 50,
    )


def delete_expense(session: Session, user_id: int, group_id: int, expense_id: int) -> None:
    """Người ghi, người trả hoặc trưởng nhóm xóa được. Xóa một lần trả nợ thì món nợ trở lại."""
    group = get_group(session, user_id, group_id, for_update=True)
    expense = session.exec(
        select(GroupExpense).where(GroupExpense.id == expense_id, GroupExpense.group_id == group_id)
    ).first()
    if expense is None:
        raise GroupExpenseNotFoundError
    lead = list_members(session, user_id, group_id)[0]
    if user_id not in (expense.user_id, expense.recorded_by, lead.user_id):
        raise GroupLeadRequiredError
    record_activity(session, group, user_id, "expense_deleted", detail=_expense_label(expense))
    session.delete(expense)
    session.commit()


def list_balances(session: Session, user_id: int, group_id: int) -> list[Balance]:
    """Số dư của mọi thành viên, và của người đã rời nhóm mà chưa hết nợ.

    Cả hai chiều đều cộng từ phần chia, nên tổng luôn bằng 0, kể cả khi tài khoản của một người tham
    gia đã bị xóa và phần của họ mất theo.
    """
    members = list_members(session, user_id, group_id)
    names = {member.user_id: member.name for member in members}
    paid = select(GroupExpense.user_id, func.sum(col(GroupExpenseShare.amount_minor)))
    owed = select(GroupExpenseShare.user_id, func.sum(col(GroupExpenseShare.amount_minor)))
    totals: defaultdict[int, int] = defaultdict(int)
    for query, payer_or_participant, sign in (
        (paid, GroupExpense.user_id, 1),
        (owed, GroupExpenseShare.user_id, -1),
    ):
        rows = session.exec(
            query.join_from(
                GroupExpense,
                GroupExpenseShare,
                col(GroupExpenseShare.expense_id) == col(GroupExpense.id),
            )
            .where(GroupExpense.group_id == group_id)
            .group_by(col(payer_or_participant))
        ).all()
        for person_id, amount_minor in rows:
            totals[person_id] += sign * int(amount_minor)  # Postgres cộng bigint ra Decimal
    former_ids = [
        person_id for person_id, total in totals.items() if total and person_id not in names
    ]
    former_members = session.exec(
        select(User).where(col(User.id).in_(former_ids)).order_by(col(User.id))
    ).all()
    return [
        Balance(person_id, name, is_member, Money(totals[person_id], "VND"))
        for person_id, name, is_member in [
            *((member.user_id, member.name, True) for member in members),
            *((person.id, person.shown_name, False) for person in former_members),
        ]
    ]


def suggest_transfers(balances: list[Balance]) -> list[Transfer]:
    """Ai trả ai để cả nhóm hết nợ: người nợ nhiều nhất trả người được nhận nhiều nhất trước.

    Mỗi lần chuyển làm ít nhất một người hết nợ, nên nhiều nhất là số người trừ một lần.
    """
    remaining = {balance.user_id: balance.amount.amount_minor for balance in balances}
    people = {balance.user_id: balance for balance in balances}
    transfers = []
    while any(remaining.values()):
        payer_id = min(remaining, key=lambda person_id: (remaining[person_id], person_id))
        receiver_id = max(remaining, key=lambda person_id: (remaining[person_id], -person_id))
        amount_minor = min(-remaining[payer_id], remaining[receiver_id])
        remaining[payer_id] += amount_minor
        remaining[receiver_id] -= amount_minor
        transfers.append(
            Transfer(people[payer_id], people[receiver_id], Money(amount_minor, "VND"))
        )
    return transfers


def settle(
    session: Session,
    user: User,
    group_id: int,
    payer_id: int,
    receiver_id: int,
    amount: Money,
    now: datetime | None = None,
) -> GroupExpense:
    """Ghi rằng người nợ đã trả. Người trả hoặc người nhận bấm được.

    Chỉ nhận đúng một dòng đang được gợi ý, tính lại trong lúc khóa nhóm. Nhờ vậy hai người cùng bấm
    thì chỉ lần đầu được ghi.
    """
    group = get_group(session, user.id, group_id, for_update=True)
    if user.id not in (payer_id, receiver_id):
        raise SettlementOutdatedError
    transfers = suggest_transfers(list_balances(session, user.id, group_id))
    if (payer_id, receiver_id, amount) not in [
        (transfer.payer.user_id, transfer.receiver.user_id, transfer.amount)
        for transfer in transfers
    ]:
        raise SettlementOutdatedError
    expense = GroupExpense(
        user_id=payer_id,
        group_id=group_id,
        recorded_by=user.id,
        amount_minor=amount.amount_minor,
        currency=amount.currency,
        description="Trả nợ",
        spent_on=logical_today_for(user, now),
        is_settlement=True,
    )
    record_activity(
        session,
        group,
        user.id,
        "debt_paid" if user.id == payer_id else "debt_received",
        people_ids=[receiver_id if user.id == payer_id else payer_id],
        detail=str(amount),
    )
    return _save_expense(session, expense, {receiver_id: amount.amount_minor})

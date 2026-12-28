"""Chi tiêu nhóm: ghi, sửa, xóa khoản chi chung (ADR-0018, ADR-0047). Không biết gì về HTTP.

Như phần tin nhắn, mọi hàm nhận người đang thao tác và kiểm tra họ ở trong nhóm. Số nợ nằm ở
debts.py, hóa đơn để hiện nằm ở bills.py.
"""

from collections.abc import Mapping
from dataclasses import dataclass, field
from datetime import date, datetime

from sqlalchemy import or_
from sqlmodel import Session, col, func, select

from stoa_keep.core.money import Money
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.modules.groups.activity import record_activity
from stoa_keep.modules.groups.bills import (
    Bill,
    SplitMethod,
    list_bills,
    split_by_items,
    split_evenly,
)
from stoa_keep.modules.groups.models import (
    GroupExpense,
    GroupExpenseShare,
    GroupMessage,
    UserGroup,
)
from stoa_keep.modules.groups.service import (
    GroupError,
    get_group,
    list_members,
)


class GroupExpenseNotFoundError(GroupError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy hóa đơn này")


class ExpenseOwnerRequiredError(GroupError):
    """Người xem thấy khoản này nhưng không phải tiền của họ. Trưởng nhóm cũng không sửa hộ được."""


class ExpenseNotRecordedError(GroupError):
    """Khoản chi chưa hợp lệ; `field` là ô cần sửa trong form."""

    def __init__(self, field: str, message: str) -> None:
        super().__init__(message)
        self.field = field


@dataclass(frozen=True)
class SharedExpenseDraft:
    """Một khoản mà chính người ghi đã trả cho cả nhóm."""

    amount: Money
    description: str
    participant_ids: frozenset[int]
    spent_on: date | None = None  # None: ngày logic hôm nay của người ghi
    split_method: SplitMethod = "even"
    # Tiền món của từng người tham gia; chia đều thì trống
    parts: Mapping[int, Money] = field(default_factory=dict)


@dataclass(frozen=True)
class SharedExpensePage:
    expenses: list[Bill]  # ghi sau đứng trước
    has_older: bool


def _clean_description(draft: SharedExpenseDraft) -> str:
    return " ".join(draft.description.replace("\0", " ").split())


def _check_draft(draft: SharedExpenseDraft, allowed_ids: set[int]) -> None:
    """`allowed_ids` là những người tham gia được khoản này."""
    if draft.amount.currency != "VND":
        raise ExpenseNotRecordedError("amount", "Chi tiêu nhóm mới chỉ dùng tiền đồng")
    if draft.amount.amount_minor > 1_000_000_000:
        raise ExpenseNotRecordedError("amount", "Mỗi hóa đơn tối đa 1 tỷ đồng")
    if not _clean_description(draft):
        raise ExpenseNotRecordedError("description", "Hãy đặt tên cho hóa đơn, ví dụ Cơm trưa")
    if len(_clean_description(draft)) > 200:
        raise ExpenseNotRecordedError("description", "Tên hóa đơn dài quá, tối đa 200 ký tự")
    if not draft.participant_ids:
        raise ExpenseNotRecordedError("participants", "Hãy chọn ít nhất một người để chia")
    if not draft.participant_ids <= allowed_ids:
        raise ExpenseNotRecordedError("participants", "Có người vừa rời nhóm. Hãy tải lại trang")
    if draft.split_method != "even":
        _check_parts(draft)


def _check_parts(draft: SharedExpenseDraft) -> None:
    if set(draft.parts) != draft.participant_ids or any(
        not 0 < part.amount_minor <= 1_000_000_000 for part in draft.parts.values()
    ):
        raise ExpenseNotRecordedError("participants", "Mỗi người tối đa 1 tỷ đồng")


def _split(draft: SharedExpenseDraft, ordered_ids: list[int]) -> dict[int, int]:
    """Phần của từng người theo cách chia đã chọn, tổng luôn đúng bằng số tiền."""
    participant_ids = [user_id for user_id in ordered_ids if user_id in draft.participant_ids]
    if draft.split_method == "even":
        return split_evenly(draft.amount, participant_ids)
    return split_by_items(
        draft.amount, {user_id: draft.parts[user_id].amount_minor for user_id in participant_ids}
    )


def _expense_label(expense: GroupExpense) -> str:
    return f"{expense.description}, {Money(expense.amount_minor, expense.currency)}"


def _check_day(user: User, spent_on: date, now: datetime | None) -> None:
    if not has_day_started(user, spent_on, now):
        raise ExpenseNotRecordedError("spent_on", "Ngày phải là hôm nay hoặc đã qua")


def record_expense(
    session: Session,
    user: User,
    group_id: int,
    draft: SharedExpenseDraft,
    now: datetime | None = None,
) -> GroupExpense:
    """Ai trả thì người đó ghi, nên không ai tạo được món nợ giữa hai người khác."""
    group = get_group(session, user.id, group_id, for_update=True)
    member_ids = [member.user_id for member in list_members(session, user.id, group_id)]
    _check_draft(draft, set(member_ids))
    spent_on = draft.spent_on or logical_today_for(user, now)
    _check_day(user, spent_on, now)
    expense = GroupExpense(
        user_id=user.id,
        group_id=group_id,
        recorded_by=user.id,
        amount_minor=draft.amount.amount_minor,
        currency=draft.amount.currency,
        description=_clean_description(draft),
        spent_on=spent_on,
        split_method=draft.split_method,
    )
    session.add(expense)
    session.flush()  # để có expense.id
    _save_shares(session, expense, draft, _split(draft, member_ids), [])
    record_activity(
        session,
        group,
        user.id,
        "expense_added",
        detail=_expense_label(expense),
        expense_id=expense.id,
        now=now,
    )
    session.commit()
    session.refresh(expense)
    return expense


def _save_shares(
    session: Session,
    expense: GroupExpense,
    draft: SharedExpenseDraft,
    amounts: dict[int, int],
    old_shares: list[GroupExpenseShare],
) -> None:
    """Ghi phần của từng người, dùng lại dòng cũ. Phần đổi số tiền thì trở lại chưa trả: số đã trả
    trước đó vẫn được trừ khi tính nợ."""
    shares = {share.user_id: share for share in old_shares}
    for user_id in shares.keys() - amounts.keys():
        session.delete(shares[user_id])
    for user_id, amount_minor in amounts.items():
        share = shares.get(user_id) or GroupExpenseShare(
            user_id=user_id, expense_id=expense.id, amount_minor=amount_minor
        )
        if share.amount_minor != amount_minor:
            share.settled_at = share.settlement_id = None
        share.amount_minor = amount_minor
        share.item_minor = (
            draft.parts[user_id].amount_minor if draft.split_method == "items" else None
        )
        session.add(share)


def edit_expense(
    session: Session,
    user: User,
    group_id: int,
    expense_id: int,
    draft: SharedExpenseDraft,
    now: datetime | None = None,
) -> GroupExpense:
    """Chỉ người đã trả hóa đơn sửa được. Lần trả nợ thì không sửa, chỉ hoàn tác.

    Người đã rời nhóm mà có trong khoản này thì vẫn giữ lại được.
    """
    group, expense = _get_changeable_expense(session, user.id, group_id, expense_id)
    if expense.is_settlement:
        raise GroupExpenseNotFoundError
    old_shares = list(
        session.exec(
            select(GroupExpenseShare)
            .where(GroupExpenseShare.expense_id == expense_id)
            .order_by(col(GroupExpenseShare.id))
        ).all()
    )
    member_ids = [member.user_id for member in list_members(session, user.id, group_id)]
    # Không trùng và giữ thứ tự: thành viên trước, rồi tới người đã rời nhóm
    ordered_ids = list(
        dict.fromkeys([*member_ids, expense.user_id, *(share.user_id for share in old_shares)])
    )
    _check_draft(draft, set(ordered_ids))
    spent_on = draft.spent_on or expense.spent_on
    if spent_on != expense.spent_on:
        _check_day(user, spent_on, now)
    expense.amount_minor = draft.amount.amount_minor
    expense.description = _clean_description(draft)
    expense.spent_on = spent_on
    expense.split_method = draft.split_method
    session.add(expense)
    _save_shares(session, expense, draft, _split(draft, ordered_ids), old_shares)
    record_activity(
        session,
        group,
        user.id,
        "expense_edited",
        detail=_expense_label(expense),
        expense_id=expense.id,
        now=now,
    )
    session.commit()
    session.refresh(expense)
    return expense


def _get_changeable_expense(
    session: Session, user_id: int, group_id: int, expense_id: int
) -> tuple[UserGroup, GroupExpense]:
    """Khóa nhóm, rồi lấy khoản mà người này được sửa và xóa: hóa đơn họ đã trả, hoặc lần trả nợ mà
    họ là một trong hai bên."""
    group = get_group(session, user_id, group_id, for_update=True)
    expense = session.exec(
        select(GroupExpense).where(GroupExpense.id == expense_id, GroupExpense.group_id == group_id)
    ).first()
    if expense is None:
        raise GroupExpenseNotFoundError
    if not list_bills(session, user_id, group_id, [expense_id])[expense_id].can_change:
        raise ExpenseOwnerRequiredError(
            "Chỉ hai người trong lần trả này mới hoàn tác được"
            if expense.is_settlement
            else "Chỉ người đã trả hóa đơn này mới sửa hoặc xóa được"
        )
    return group, expense


def get_changeable_bill(session: Session, user_id: int, group_id: int, expense_id: int) -> Bill:
    """Hóa đơn sắp được sửa. Không thấy thì báo lỗi, không có quyền sửa thì cũng báo lỗi."""
    bill = get_bill(session, user_id, group_id, expense_id)
    if bill.is_settlement:
        raise GroupExpenseNotFoundError
    if not bill.can_change:
        raise ExpenseOwnerRequiredError("Chỉ người đã trả hóa đơn này mới sửa hoặc xóa được")
    return bill


def get_bill(session: Session, user_id: int, group_id: int, expense_id: int) -> Bill:
    """Một hóa đơn hoặc một lần trả nợ. Mọi thành viên xem được."""
    get_group(session, user_id, group_id)
    bill = list_bills(session, user_id, group_id, [expense_id]).get(expense_id)
    if bill is None:
        raise GroupExpenseNotFoundError
    return bill


def list_pinned_bills(session: Session, user_id: int, group_id: int) -> list[Bill]:
    """Hóa đơn ghim ở đầu cuộc trò chuyện của riêng người này: những cái họ chưa trả lại, rồi tới
    những cái họ đã trả trước mà còn chờ người khác. Xong phần mình thì hóa đơn tự rời chỗ ghim."""
    get_group(session, user_id, group_id)
    expense_ids = session.exec(
        select(GroupExpense.id)
        .join(GroupExpenseShare, col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
        .where(
            GroupExpense.group_id == group_id,
            col(GroupExpense.is_settlement).is_(False),
            col(GroupExpense.is_netted_in_group).is_(False),
            col(GroupExpenseShare.user_id) != col(GroupExpense.user_id),
            col(GroupExpenseShare.settled_at).is_(None),
            col(GroupExpenseShare.amount_minor) > 0,
            or_(col(GroupExpense.user_id) == user_id, col(GroupExpenseShare.user_id) == user_id),
        )
        .distinct()
        .order_by(col(GroupExpense.id).desc())
        .limit(20)
    ).all()
    bills = list_bills(session, user_id, group_id, expense_ids)
    return sorted(bills.values(), key=lambda bill: (bill.payer_id == user_id, -bill.id))


def list_expenses(
    session: Session, user_id: int, group_id: int, before_id: int | None = None
) -> SharedExpensePage:
    """50 khoản ghi gần nhất, hoặc 50 khoản ghi trước khoản `before_id`."""
    get_group(session, user_id, group_id)
    query = (
        select(GroupExpense.id)
        .where(GroupExpense.group_id == group_id)
        .order_by(col(GroupExpense.id).desc())
        .limit(51)
    )
    if before_id is not None:
        query = query.where(col(GroupExpense.id) < before_id)
    expense_ids = session.exec(query).all()
    bills = list_bills(session, user_id, group_id, expense_ids[:50])
    return SharedExpensePage(
        expenses=[bills[expense_id] for expense_id in expense_ids[:50] if expense_id in bills],
        has_older=len(expense_ids) > 50,
    )


def delete_expense(session: Session, user_id: int, group_id: int, expense_id: int) -> None:
    """Xóa hóa đơn mình đã trả, hoặc hoàn tác một lần trả nợ của mình: món nợ trở lại, và các
    hóa đơn nó đã trả lại thành chưa trả."""
    group, expense = _get_changeable_expense(session, user_id, group_id, expense_id)
    for share in session.exec(
        select(GroupExpenseShare).where(GroupExpenseShare.settlement_id == expense_id)
    ).all():
        share.settled_at = share.settlement_id = None
        session.add(share)
    for message in session.exec(
        select(GroupMessage)
        .where(GroupMessage.expense_id == expense_id)
        .order_by(col(GroupMessage.id))
    ).all():
        # Dòng báo còn lại nhưng không mở ra được nữa, trang đang mở phải vẽ lại dòng đó
        group.last_revision += 1
        message.changed_revision = group.last_revision
        message.expense_id = None
        session.add(message)
    if expense.is_settlement:
        receiver_ids = session.exec(
            select(GroupExpenseShare.user_id).where(GroupExpenseShare.expense_id == expense_id)
        ).all()
        record_activity(
            session,
            group,
            user_id,
            "payment_undone",
            people_ids={expense.user_id, *receiver_ids} - {user_id},
            detail=str(Money(expense.amount_minor, expense.currency)),
        )
    else:
        record_activity(session, group, user_id, "expense_deleted", detail=_expense_label(expense))
    session.delete(expense)
    session.commit()


def get_month_total(session: Session, user_id: int, group_id: int, today: date) -> Money:
    """Tháng của `today` cả nhóm đã chi bao nhiêu, không tính các lần trả nợ."""
    get_group(session, user_id, group_id)
    total = session.exec(
        select(func.sum(col(GroupExpense.amount_minor))).where(
            GroupExpense.group_id == group_id,
            col(GroupExpense.is_settlement).is_(False),
            col(GroupExpense.spent_on) >= today.replace(day=1),
        )
    ).one()
    return Money(int(total or 0), "VND")

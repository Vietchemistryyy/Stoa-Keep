"""Ai nợ ai trong nhóm: tính theo từng cặp người, kèm những hóa đơn tạo ra số nợ (ADR-0047).

Khoản ghi trước ADR-0047 được bù trừ chung cả nhóm như cũ, phần còn lại của chúng nằm trong
`Debt.carried`.
"""

from collections import defaultdict
from dataclasses import dataclass, field
from datetime import datetime

from sqlalchemy import ColumnElement, or_
from sqlmodel import Session, col, func, select

from stoa_keep.core.clock import as_utc, utc_now
from stoa_keep.core.money import Money, sum_money
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.groups.activity import record_activity
from stoa_keep.modules.groups.models import GroupExpense, GroupExpenseShare, UserGroup
from stoa_keep.modules.groups.service import GroupError, get_group, list_members


class SettlementOutdatedError(GroupError):
    def __init__(self) -> None:
        super().__init__("Số nợ vừa thay đổi. Hãy xem lại số mới bên dưới")


@dataclass(frozen=True)
class UnpaidShare:
    """Phần chưa trả của một người trong một hóa đơn."""

    share_id: int
    expense_id: int
    description: str
    amount: Money
    recorded_at: datetime


@dataclass(frozen=True)
class Debt:
    """Mọi khoản qua lại giữa `person` và người đang xem."""

    user_id: int
    name: str
    avatar_version: str | None
    is_member: bool
    own_shares: list[UnpaidShare]  # người xem chưa trả `person`
    their_shares: list[UnpaidShare]  # `person` chưa trả người xem
    # Phần không gắn với hóa đơn nào còn mở, dương là người xem nợ: khoản ghi trước ADR-0047, hoặc
    # hóa đơn đã trả rồi mới bị sửa, bị xóa. Âm cũng là phần đã trả khi mới trả một phần
    carried: Money

    @property
    def own_total(self) -> Money:
        """Số người xem phải trả nếu không trừ phần `person` đang nợ lại."""
        return sum_money(
            [share.amount for share in self.own_shares] + [max(self.carried, Money.zero("VND"))],
            "VND",
        )

    @property
    def their_total(self) -> Money:
        return sum_money(
            [share.amount for share in self.their_shares] + [max(-self.carried, Money.zero("VND"))],
            "VND",
        )

    @property
    def to_pay(self) -> Money:
        """Sau khi trừ qua lại: dương là người xem cần trả, âm là được nhận."""
        return self.own_total - self.their_total


@dataclass(frozen=True)
class GroupDebt:
    """Một dòng của bảng nợ cả nhóm, đã trừ phần hai người nợ lại nhau."""

    debtor_id: int
    debtor_name: str
    creditor_id: int
    creditor_name: str
    amount: Money


@dataclass
class _PairTotals:
    own_shares: list[UnpaidShare] = field(default_factory=list)
    their_shares: list[UnpaidShare] = field(default_factory=list)
    net_minor: int = 0

    def debt(self, person: User, *, is_member: bool) -> Debt:
        """Phần chênh giữa số nợ thật và các hóa đơn còn mở chính là phần mang sang."""
        unpaid_minor = sum(share.amount.amount_minor for share in self.own_shares) - sum(
            share.amount.amount_minor for share in self.their_shares
        )
        return Debt(
            user_id=person.id,
            name=person.shown_name,
            avatar_version=person.avatar_version,
            is_member=is_member,
            own_shares=self.own_shares,
            their_shares=self.their_shares,
            carried=Money(self.net_minor - unpaid_minor, "VND"),
        )


def suggest_transfers(balances: dict[int, int]) -> list[tuple[int, int, int]]:
    """Ai trả ai để mọi số dư về 0: người nợ nhiều nhất trả người được nhận nhiều nhất trước.

    Trả các bộ (người trả, người nhận, số tiền). Mỗi lần chuyển làm ít nhất một người hết nợ, nên
    nhiều nhất là số người trừ một lần.
    """
    remaining = dict(balances)
    transfers = []
    while any(remaining.values()):
        payer_id = min(remaining, key=lambda person_id: (remaining[person_id], person_id))
        receiver_id = max(remaining, key=lambda person_id: (remaining[person_id], -person_id))
        amount_minor = min(-remaining[payer_id], remaining[receiver_id])
        remaining[payer_id] += amount_minor
        remaining[receiver_id] -= amount_minor
        transfers.append((payer_id, receiver_id, amount_minor))
    return transfers


def _sum_by_pair(session: Session, *conditions: ColumnElement[bool]) -> list[tuple[int, int, int]]:
    """Tổng phần chia theo (người trả tiền, người có phần). Cộng từ phần chia nên tổng số dư của cả
    nhóm luôn bằng 0, kể cả khi phần của một tài khoản đã xóa mất theo."""
    rows = session.exec(
        select(
            GroupExpense.user_id,
            GroupExpenseShare.user_id,
            func.sum(col(GroupExpenseShare.amount_minor)),
        )
        .join(GroupExpenseShare, col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
        .where(col(GroupExpense.user_id) != col(GroupExpenseShare.user_id), *conditions)
        .group_by(col(GroupExpense.user_id), col(GroupExpenseShare.user_id))
    ).all()
    # Postgres cộng bigint ra Decimal
    return [(payer_id, person_id, int(total)) for payer_id, person_id, total in rows]


def _netted_transfers(session: Session, group_id: int) -> list[tuple[int, int, int]]:
    """Ai còn trả ai cho các khoản ghi trước ADR-0047."""
    balances: defaultdict[int, int] = defaultdict(int)
    for payer_id, person_id, total in _sum_by_pair(
        session,
        col(GroupExpense.group_id) == group_id,
        col(GroupExpense.is_netted_in_group).is_(True),
    ):
        balances[payer_id] += total
        balances[person_id] -= total
    return suggest_transfers(balances)


def _collect_pairs(session: Session, viewer_id: int, group_id: int) -> dict[int, _PairTotals]:
    pairs: defaultdict[int, _PairTotals] = defaultdict(_PairTotals)
    since_adr_0047 = [
        col(GroupExpense.group_id) == group_id,
        col(GroupExpense.is_netted_in_group).is_(False),
        or_(
            col(GroupExpense.user_id) == viewer_id,
            col(GroupExpenseShare.user_id) == viewer_id,
        ),
    ]
    for payer_id, person_id, total in _sum_by_pair(session, *since_adr_0047):
        if person_id == viewer_id:
            pairs[payer_id].net_minor += total
        else:
            pairs[person_id].net_minor -= total
    for payer_id, receiver_id, total in _netted_transfers(session, group_id):
        if payer_id == viewer_id:
            pairs[receiver_id].net_minor += total
        elif receiver_id == viewer_id:
            pairs[payer_id].net_minor -= total
    for expense, share in session.exec(
        select(GroupExpense, GroupExpenseShare)
        .join(GroupExpenseShare, col(GroupExpenseShare.expense_id) == col(GroupExpense.id))
        .where(
            *since_adr_0047,
            col(GroupExpense.user_id) != col(GroupExpenseShare.user_id),
            col(GroupExpense.is_settlement).is_(False),
            col(GroupExpenseShare.settled_at).is_(None),
            col(GroupExpenseShare.amount_minor) > 0,
        )
        .order_by(col(GroupExpense.id))
    ).all():
        unpaid = UnpaidShare(
            share.id,
            expense.id,
            expense.description,
            Money(share.amount_minor, expense.currency),
            as_utc(expense.created_at),
        )
        if share.user_id == viewer_id:
            pairs[expense.user_id].own_shares.append(unpaid)
        else:
            pairs[share.user_id].their_shares.append(unpaid)
    return pairs


def _debts_of(
    session: Session, person_id: int, group_id: int, member_ids: set[int]
) -> dict[int, Debt]:
    pairs = _collect_pairs(session, person_id, group_id)
    people = session.exec(select(User).where(col(User.id).in_(pairs))).all()
    debts = [pairs[person.id].debt(person, is_member=person.id in member_ids) for person in people]
    return {
        debt.user_id: debt
        for debt in debts
        if debt.own_shares or debt.their_shares or debt.carried.amount_minor
    }


def list_debts(session: Session, user_id: int, group_id: int) -> list[Debt]:
    """Những người mà user này còn khoản qua lại, kể cả người đã rời nhóm; số lớn đứng trước."""
    member_ids = {member.user_id for member in list_members(session, user_id, group_id)}
    return sorted(
        _debts_of(session, user_id, group_id, member_ids).values(),
        key=lambda debt: (-abs(debt.to_pay.amount_minor), debt.user_id),
    )


def list_group_debts(session: Session, user_id: int, group_id: int) -> list[GroupDebt]:
    """Ai trong nhóm nợ ai, mỗi cặp người nhiều nhất một dòng. Dòng của người xem đứng trước, sau đó
    xếp theo người nợ. Mọi thành viên xem được, như với các hóa đơn (ADR-0047)."""
    get_group(session, user_id, group_id)
    owed: defaultdict[tuple[int, int], int] = defaultdict(int)  # (người nợ, chủ nợ)
    for creditor_id, debtor_id, total in _sum_by_pair(
        session,
        col(GroupExpense.group_id) == group_id,
        col(GroupExpense.is_netted_in_group).is_(False),
    ):
        owed[debtor_id, creditor_id] += total
    for debtor_id, creditor_id, total in _netted_transfers(session, group_id):
        owed[debtor_id, creditor_id] += total
    left_over = {pair: total - owed.get(pair[::-1], 0) for pair, total in owed.items()}
    # Cặp chỉ có một chiều mà số âm (trả thừa sau khi hóa đơn bị sửa) là nợ theo chiều ngược lại
    debts = {pair: total for pair, total in left_over.items() if total > 0} | {
        pair[::-1]: -total for pair, total in left_over.items() if total < 0
    }
    people = session.exec(
        select(User).where(col(User.id).in_({person_id for pair in debts for person_id in pair}))
    ).all()
    names = {person.id: person.shown_name for person in people}
    return sorted(
        (
            GroupDebt(
                debtor_id, names[debtor_id], creditor_id, names[creditor_id], Money(total, "VND")
            )
            for (debtor_id, creditor_id), total in debts.items()
        ),
        key=lambda debt: (
            user_id not in (debt.debtor_id, debt.creditor_id),
            debt.debtor_id != user_id,
            debt.debtor_name.casefold(),
            debt.debtor_id,
            -debt.amount.amount_minor,
        ),
    )


def settle(
    session: Session,
    user: User,
    group_id: int,
    payer_id: int,
    receiver_id: int,
    amount: Money,
    *,
    part: Money | None = None,
    offsets_debts: bool = True,
    now: datetime | None = None,
) -> GroupExpense | None:
    """Ghi rằng người nợ đã trả. Người trả hoặc người nhận bấm được.

    `amount` là cả số nợ mà người bấm đang thấy, `part` là số thực trả nếu mới trả một phần. Trả một
    phần thì các hóa đơn vẫn để chưa trả, lần trả hết phần còn lại mới đóng chúng.

    `offsets_debts` là trừ phần hai bên nợ lại nhau; không trừ thì các khoản của người nhận vẫn còn.
    Số tiền phải đúng bằng số tính lại trong lúc khóa nhóm, nên hai người cùng bấm thì chỉ lần đầu
    được ghi. Hai bên nợ nhau vừa bằng nhau thì không có lần trả nào, trả về None.
    """
    group = get_group(session, user.id, group_id, for_update=True)
    if user.id not in (payer_id, receiver_id):
        raise SettlementOutdatedError
    debt = _debts_of(session, payer_id, group_id, set()).get(receiver_id)
    if debt is None or amount != (debt.to_pay if offsets_debts else debt.own_total):
        raise SettlementOutdatedError
    if amount.amount_minor == 0 and not offsets_debts:
        raise SettlementOutdatedError
    if part and not Money.zero("VND") < part < amount:
        raise SettlementOutdatedError
    settlement = _save_settlement(session, user, group, payer_id, receiver_id, part or amount, now)
    if part:
        session.commit()
        return settlement
    covered = debt.own_shares + (debt.their_shares if offsets_debts else [])
    for share in session.exec(
        select(GroupExpenseShare).where(
            col(GroupExpenseShare.id).in_([share.share_id for share in covered])
        )
    ).all():
        share.settled_at = now or utc_now()
        share.settlement_id = settlement.id if settlement else None
        session.add(share)
    session.commit()
    return settlement


def _save_settlement(
    session: Session,
    user: User,
    group: UserGroup,
    payer_id: int,
    receiver_id: int,
    amount: Money,
    now: datetime | None,
) -> GroupExpense | None:
    """Thêm lần trả và dòng báo. Số tiền 0 thì chỉ có dòng báo."""
    other_id = receiver_id if user.id == payer_id else payer_id
    if amount.amount_minor == 0:
        record_activity(session, group, user.id, "debts_offset", people_ids=[other_id], now=now)
        return None
    settlement = GroupExpense(
        user_id=payer_id,
        group_id=group.id,
        recorded_by=user.id,
        amount_minor=amount.amount_minor,
        currency=amount.currency,
        description="Trả nợ",
        spent_on=logical_today_for(user, now),
        is_settlement=True,
        # Người nhận tự ghi thì họ đã thấy tiền về
        received_confirmed_at=(now or utc_now()) if user.id == receiver_id else None,
    )
    session.add(settlement)
    session.flush()  # để có settlement.id
    session.add(
        GroupExpenseShare(
            user_id=receiver_id, expense_id=settlement.id, amount_minor=amount.amount_minor
        )
    )
    record_activity(
        session,
        group,
        user.id,
        "debt_paid" if user.id == payer_id else "debt_received",
        people_ids=[other_id],
        detail=str(amount),
        expense_id=settlement.id,
        now=now,
    )
    return settlement

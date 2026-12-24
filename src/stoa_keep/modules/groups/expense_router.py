"""Route của chi tiêu nhóm, gắn vào router của module nên dùng chung cách đổi lỗi thành 404, 403.

Mọi thao tác là form thường gửi POST rồi chuyển về trang; `hx-boost` trong template thay tại chỗ.
"""

from dataclasses import dataclass, field
from datetime import date
from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.money import Money, MoneyError, sum_money
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date
from stoa_keep.modules.groups import expense_service, service
from stoa_keep.modules.groups.models import GroupExpense
from stoa_keep.modules.groups.pushes import expense_pushes
from stoa_keep.modules.groups.templating import templates

router = APIRouter()


@dataclass(frozen=True)
class ExpenseForm:
    """Những gì người dùng đã nhập, để hiện lại khi có ô chưa hợp lệ."""

    amount: str
    description: str
    spent_on: str
    payer_id: int
    participant_ids: list[int]
    errors: dict[str, str] = field(default_factory=dict)


def balance_context(session: Session, user: User, group_id: int) -> dict[str, object]:
    """Biến mà `_expense_position.html` cần: người đang xem còn nợ hay được nhận bao nhiêu."""
    balances = expense_service.list_balances(session, user.id, group_id)
    transfers = expense_service.suggest_transfers(balances)
    own_transfers = [
        transfer
        for transfer in transfers
        if user.id in (transfer.payer.user_id, transfer.receiver.user_id)
    ]
    return {
        "group_id": group_id,
        "viewer_id": user.id,
        "balances": balances,
        "transfers": transfers,
        "own_transfers": own_transfers,
        "own_total": sum_money([transfer.amount for transfer in own_transfers], "VND"),
    }


def _blank_form(user: User, members: list[service.GroupMember]) -> ExpenseForm:
    """Mặc định là khoản mình trả hôm nay, chia cho cả nhóm."""
    return ExpenseForm(
        amount="",
        description="",
        spent_on=format_date(logical_today_for(user)),
        payer_id=user.id,
        participant_ids=[member.user_id for member in members],
    )


def _expenses_page(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    *,
    form: ExpenseForm | None = None,
    before: int | None = None,
    settlement_error: str | None = None,
) -> HTMLResponse:
    group_name = service.get_group(session, user.id, group_id).name
    members = service.list_members(session, user.id, group_id)
    return templates.TemplateResponse(
        request,
        "groups/expenses.html",
        {
            **balance_context(session, user, group_id),
            "group_name": group_name,
            "members": members,
            "page": expense_service.list_expenses(session, user.id, group_id, before),
            "is_older_page": bool(before),
            "today": logical_today_for(user),
            "form": form or _blank_form(user, members),
            "settlement_error": settlement_error,
        },
        status_code=400 if settlement_error or (form and form.errors) else 200,
    )


def _expense_sheet(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    *,
    form: ExpenseForm | None = None,
    settlement_error: str | None = None,
    has_new_expense: bool = False,
) -> HTMLResponse:
    """Bảng chi tiêu mở trong cuộc trò chuyện. Ghi xong thì khung chat lấy ngay dòng báo mới."""
    members = service.list_members(session, user.id, group_id)
    return templates.TemplateResponse(
        request,
        "groups/_expense_sheet.html",
        {
            **balance_context(session, user, group_id),
            "members": members,
            "recent_expenses": expense_service.list_expenses(session, user.id, group_id).expenses[
                :5
            ],
            "form": form or _blank_form(user, members),
            "settlement_error": settlement_error,
        },
        status_code=400 if settlement_error or (form and form.errors) else 200,
        headers={"HX-Trigger": "expense-recorded"} if has_new_expense else None,
    )


def _draft_from_form(form: ExpenseForm) -> expense_service.SharedExpenseDraft | None:
    """Đổi chữ trong form thành số tiền và ngày; ô nào sai thì ghi vào `form.errors`."""
    amount: Money | None = None
    spent_on: date | None = None
    try:
        amount = Money.parse(form.amount, "VND")
    except MoneyError:
        form.errors["amount"] = "Viết số tiền như 50000, 50.000 hoặc 50k"
    try:
        spent_on = parse_date(form.spent_on) if form.spent_on else None
    except ValueError:
        form.errors["spent_on"] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026"
    if amount is None or form.errors:
        return None
    return expense_service.SharedExpenseDraft(
        amount=amount,
        description=form.description,
        payer_id=form.payer_id,
        participant_ids=frozenset(form.participant_ids),
        spent_on=spent_on,
    )


def _send_expense_pushes(
    background: BackgroundTasks, session: Session, user: User, expense: GroupExpense
) -> None:
    for push in expense_pushes(session, user, expense):
        background.add_task(send_push, *push)


def _record_from_form(
    background: BackgroundTasks, session: Session, user: User, group_id: int, form: ExpenseForm
) -> bool:
    """Ghi khoản chi. Chưa hợp lệ thì trả về False, lý do nằm trong `form.errors`."""
    service.get_group(session, user.id, group_id)  # người ngoài nhận 404 trước khi xét form
    draft = _draft_from_form(form)
    if draft is None:
        return False
    try:
        expense = expense_service.record_expense(session, user, group_id, draft)
    except expense_service.ExpenseNotRecordedError as error:
        form.errors[error.field] = str(error)
        return False
    _send_expense_pushes(background, session, user, expense)
    return True


@router.get("/{group_id}/expenses", response_class=HTMLResponse)
def expenses_page(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    before: int | None = None,
) -> HTMLResponse:
    """Số nợ, form ghi và danh sách. `?before=120` xem các khoản ghi trước khoản số 120."""
    return _expenses_page(request, session, user, group_id, before=before)


@router.post("/{group_id}/expenses")
def record_expense(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    amount: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    spent_on: Annotated[str, Form()] = "",
    payer: Annotated[int, Form()] = 0,
    participants: Annotated[list[int] | None, Form()] = None,
) -> Response:
    form = ExpenseForm(amount, description, spent_on, payer, participants or [])
    if _record_from_form(background, session, user, group_id, form):
        return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)
    return _expenses_page(request, session, user, group_id, form=form)


@router.post("/{group_id}/expenses/{group_expense_id}/delete")
def delete_expense(
    group_id: int, group_expense_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    expense_service.delete_expense(session, user.id, group_id, group_expense_id)
    return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)


@router.post("/{group_id}/settlements")
def settle(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    payer: Annotated[int, Form()] = 0,
    receiver: Annotated[int, Form()] = 0,
    amount_minor: Annotated[int, Form()] = 0,
) -> Response:
    """Đánh dấu đã trả một dòng trong phần gợi ý ai trả ai."""
    try:
        settlement = expense_service.settle(
            session, user, group_id, payer, receiver, Money(amount_minor, "VND")
        )
    except expense_service.SettlementOutdatedError as error:
        return _expenses_page(request, session, user, group_id, settlement_error=str(error))
    _send_expense_pushes(background, session, user, settlement)
    return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)


# ---------- Mảnh HTML cho HTMX: bảng chi tiêu trong cuộc trò chuyện ----------


@router.get("/{group_id}/partials/expenses", response_class=HTMLResponse)
def expense_sheet(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    return _expense_sheet(request, session, user, group_id)


@router.post("/{group_id}/partials/expenses", response_class=HTMLResponse)
def record_expense_in_place(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    amount: Annotated[str, Form()] = "",
    description: Annotated[str, Form()] = "",
    payer: Annotated[int, Form()] = 0,
    participants: Annotated[list[int] | None, Form()] = None,
) -> HTMLResponse:
    """Form ngắn: ngày luôn là hôm nay. Ghi cho ngày khác thì vào trang Chi tiêu nhóm."""
    form = ExpenseForm(amount, description, "", payer, participants or [])
    if _record_from_form(background, session, user, group_id, form):
        return _expense_sheet(request, session, user, group_id, has_new_expense=True)
    return _expense_sheet(request, session, user, group_id, form=form)


@router.post("/{group_id}/partials/settlements", response_class=HTMLResponse)
def settle_in_place(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    payer: Annotated[int, Form()] = 0,
    receiver: Annotated[int, Form()] = 0,
    amount_minor: Annotated[int, Form()] = 0,
) -> HTMLResponse:
    try:
        settlement = expense_service.settle(
            session, user, group_id, payer, receiver, Money(amount_minor, "VND")
        )
    except expense_service.SettlementOutdatedError as error:
        return _expense_sheet(request, session, user, group_id, settlement_error=str(error))
    _send_expense_pushes(background, session, user, settlement)
    return _expense_sheet(request, session, user, group_id, has_new_expense=True)

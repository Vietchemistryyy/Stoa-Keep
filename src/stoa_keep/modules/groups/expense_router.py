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
from stoa_keep.core.money import Money, MoneyError
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date
from stoa_keep.modules.groups import expense_service, service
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
    balances = expense_service.list_balances(session, user.id, group_id)
    today = logical_today_for(user)
    return templates.TemplateResponse(
        request,
        "groups/expenses.html",
        {
            "group_id": group_id,
            "group_name": group_name,
            "members": members,
            "viewer_id": user.id,
            "balances": balances,
            "transfers": expense_service.suggest_transfers(balances),
            "page": expense_service.list_expenses(session, user.id, group_id, before),
            "is_older_page": bool(before),
            "today": today,
            "form": form
            or ExpenseForm(
                amount="",
                description="",
                spent_on=format_date(today),
                payer_id=user.id,
                participant_ids=[member.user_id for member in members],
            ),
            "settlement_error": settlement_error,
        },
        status_code=400 if settlement_error or (form and form.errors) else 200,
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
    service.get_group(session, user.id, group_id)  # người ngoài nhận 404 trước khi xét form
    form = ExpenseForm(amount, description, spent_on, payer, participants or [])
    draft = _draft_from_form(form)
    if draft:
        try:
            expense = expense_service.record_expense(session, user, group_id, draft)
            for push in expense_pushes(session, user, expense):
                background.add_task(send_push, *push)
            return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)
        except expense_service.ExpenseNotRecordedError as error:
            form.errors[error.field] = str(error)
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
    for push in expense_pushes(session, user, settlement):
        background.add_task(send_push, *push)
    return RedirectResponse(f"/groups/{group_id}/expenses", status_code=303)

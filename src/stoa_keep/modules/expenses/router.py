"""Route của module chi tiêu: chỉ đọc input, gọi service, chọn template. Không có logic nghiệp vụ.

Form HTML thường chỉ gửi được GET và POST, nên sửa và ẩn dùng POST tới đường dẫn có động từ
(`/rename`, `/archive`). Khi có HTMX (#18) có thể đổi sang PUT, DELETE như system design mục 7.
"""

from datetime import date
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.money import Money, MoneyError, format_amount
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.schemas import NOTE_MAX_LENGTH, CategoryInput
from stoa_keep.modules.expenses.templating import templates

router = APIRouter(prefix="/expenses", tags=["expenses"])

CATEGORY_NAME_RULE = "Tên danh mục cần từ 1 đến 50 ký tự."


def _categories_page(
    request: Request, session, user_id: int, error: str | None = None, status: int = 200
):
    return templates.TemplateResponse(
        request,
        "expenses/categories.html",
        {
            "categories": service.list_categories(session, user_id, include_archived=True),
            "error": error,
        },
        status_code=status,
    )


def _parse_category_name(name: str) -> str:
    return CategoryInput(name=name).name


@router.get("/categories", response_class=HTMLResponse)
def categories_page(request: Request, user: CurrentUser, session: DatabaseSession):
    return _categories_page(request, session, user.id)


@router.post("/categories")
def create_category(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
):
    try:
        service.create_category(session, user.id, _parse_category_name(name))
    except ValidationError:
        return _categories_page(request, session, user.id, CATEGORY_NAME_RULE, status=400)
    except service.ExpenseError as error:
        return _categories_page(request, session, user.id, str(error), status=400)
    return RedirectResponse("/expenses/categories", status_code=303)


@router.post("/categories/{category_id}/rename")
def rename_category(
    request: Request,
    category_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
):
    try:
        service.rename_category(session, user.id, category_id, _parse_category_name(name))
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404) from error
    except ValidationError:
        return _categories_page(request, session, user.id, CATEGORY_NAME_RULE, status=400)
    except service.ExpenseError as error:
        return _categories_page(request, session, user.id, str(error), status=400)
    return RedirectResponse("/expenses/categories", status_code=303)


@router.post("/categories/{category_id}/archive")
def archive_category(category_id: int, user: CurrentUser, session: DatabaseSession):
    return _set_archived(session, user.id, category_id, archived=True)


@router.post("/categories/{category_id}/unarchive")
def unarchive_category(category_id: int, user: CurrentUser, session: DatabaseSession):
    return _set_archived(session, user.id, category_id, archived=False)


def _set_archived(session, user_id: int, category_id: int, archived: bool):
    try:
        service.set_category_archived(session, user_id, category_id, archived)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404) from error
    return RedirectResponse("/expenses/categories", status_code=303)


# ---------- Khoản chi ----------


class ExpenseFormError(ValueError):
    pass


def _draft_from_form(
    user: User, amount: str, category_id: str, note: str, spent_on: str
) -> service.ExpenseDraft:
    """Đổi chữ trong form thành `ExpenseDraft`; lỗi nào cũng thành một câu dễ hiểu."""
    try:
        money = Money.parse(amount, user.default_currency)
    except MoneyError as error:
        raise ExpenseFormError(
            "Số tiền không hợp lệ. Ví dụ hợp lệ: 50000, 50.000 hoặc 50k."
        ) from error
    if not category_id.isdigit():
        raise ExpenseFormError("Hãy chọn một danh mục.")
    if len(note) > NOTE_MAX_LENGTH:
        raise ExpenseFormError(f"Ghi chú tối đa {NOTE_MAX_LENGTH} ký tự.")
    try:
        day = date.fromisoformat(spent_on) if spent_on else None
    except ValueError as error:
        raise ExpenseFormError("Ngày không hợp lệ.") from error
    return service.ExpenseDraft(category_id=int(category_id), amount=money, note=note, spent_on=day)


def _category_names(session, user_id: int) -> dict[int, str]:
    categories = service.list_categories(session, user_id, include_archived=True)
    return {category.id: category.name for category in categories}


def _parse_month(month: str | None, today: date) -> date:
    """`2026-12` thành ngày 1/12/2026. Không có thì lấy tháng của ngày logic hôm nay."""
    if not month:
        return today.replace(day=1)
    try:
        year_text, month_text = month.split("-")
        return date(int(year_text), int(month_text), 1)
    except ValueError as error:
        raise HTTPException(status_code=400, detail="Tháng phải có dạng YYYY-MM") from error


def _expenses_page(
    request: Request,
    session,
    user: User,
    month: date | None = None,
    form: dict | None = None,
    error: str | None = None,
    status: int = 200,
):
    today = logical_today_for(user)
    month = month or today.replace(day=1)
    return templates.TemplateResponse(
        request,
        "expenses/index.html",
        {
            "today": today,
            "categories": service.list_categories(session, user.id),
            "category_names": _category_names(session, user.id),
            "summary": service.month_summary(session, user.id, month.year, month.month),
            "zero": Money.zero(user.default_currency),
            "expense_money": service.expense_money,
            "form": form or {},
            "error": error,
        },
        status_code=status,
    )


@router.get("", response_class=HTMLResponse)
def expenses_page(
    request: Request, user: CurrentUser, session: DatabaseSession, month: str | None = None
):
    """Form ghi nhanh và danh sách khoản chi của một tháng, nhóm theo ngày, có tổng."""
    return _expenses_page(request, session, user, _parse_month(month, logical_today_for(user)))


@router.get("/day/{day}", response_class=HTMLResponse)
def expenses_day_page(request: Request, day: date, user: CurrentUser, session: DatabaseSession):
    return templates.TemplateResponse(
        request,
        "expenses/day.html",
        {
            "summary": service.day_summary(session, user.id, day),
            "zero": Money.zero(user.default_currency),
            "category_names": _category_names(session, user.id),
            "expense_money": service.expense_money,
        },
    )


@router.post("")
def create_expense(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    amount: Annotated[str, Form()] = "",
    category_id: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    spent_on: Annotated[str, Form()] = "",
):
    form = {"amount": amount, "category_id": category_id, "note": note, "spent_on": spent_on}
    try:
        draft = _draft_from_form(user, amount, category_id, note, spent_on)
        service.create_expense(session, user, draft)
    except (ExpenseFormError, service.ExpenseError) as error:
        return _expenses_page(request, session, user, form=form, error=str(error), status=400)
    # Post/Redirect/Get: tải lại trang không gửi lại form, không ghi trùng khoản chi
    return RedirectResponse("/expenses", status_code=303)


def _get_expense_or_404(session, user_id: int, expense_id: int):
    try:
        return service.get_expense(session, user_id, expense_id)
    except service.ExpenseNotFoundError as error:
        raise HTTPException(status_code=404) from error


def _edit_page(request, session, user, expense, form=None, error=None, status=200):
    money = service.expense_money(expense)
    categories = [
        category
        for category in service.list_categories(session, user.id, include_archived=True)
        if not category.is_archived or category.id == expense.category_id
    ]
    return templates.TemplateResponse(
        request,
        "expenses/edit.html",
        {
            "expense": expense,
            "categories": categories,
            "form": form
            or {
                "amount": format_amount(money),
                "category_id": str(expense.category_id),
                "note": expense.note or "",
                "spent_on": expense.spent_on.isoformat(),
            },
            "money": money,
            "error": error,
        },
        status_code=status,
    )


@router.get("/{expense_id}/edit", response_class=HTMLResponse)
def edit_expense_page(
    request: Request, expense_id: int, user: CurrentUser, session: DatabaseSession
):
    expense = _get_expense_or_404(session, user.id, expense_id)
    return _edit_page(request, session, user, expense)


@router.post("/{expense_id}/edit")
def update_expense(
    request: Request,
    expense_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    amount: Annotated[str, Form()] = "",
    category_id: Annotated[str, Form()] = "",
    note: Annotated[str, Form()] = "",
    spent_on: Annotated[str, Form()] = "",
):
    expense = _get_expense_or_404(session, user.id, expense_id)
    form = {"amount": amount, "category_id": category_id, "note": note, "spent_on": spent_on}
    try:
        draft = _draft_from_form(user, amount, category_id, note, spent_on)
        service.update_expense(session, user.id, expense.id, draft)
    except (ExpenseFormError, service.ExpenseError) as error:
        return _edit_page(request, session, user, expense, form, str(error), status=400)
    return RedirectResponse("/expenses", status_code=303)


@router.get("/{expense_id}/delete", response_class=HTMLResponse)
def delete_expense_page(
    request: Request, expense_id: int, user: CurrentUser, session: DatabaseSession
):
    """Trang xác nhận trước khi xóa (EXP-02). Xóa là xóa hẳn."""
    expense = _get_expense_or_404(session, user.id, expense_id)
    return templates.TemplateResponse(
        request,
        "expenses/delete.html",
        {
            "expense": expense,
            "money": service.expense_money(expense),
            "category_name": _category_names(session, user.id).get(expense.category_id, ""),
        },
    )


@router.post("/{expense_id}/delete")
def delete_expense(expense_id: int, user: CurrentUser, session: DatabaseSession):
    try:
        service.delete_expense(session, user.id, expense_id)
    except service.ExpenseNotFoundError as error:
        raise HTTPException(status_code=404) from error
    return RedirectResponse("/expenses", status_code=303)

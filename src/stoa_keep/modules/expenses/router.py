"""Route của module chi tiêu: chỉ đọc input, gọi service, chọn template. Không có logic nghiệp vụ.

Form HTML thường chỉ gửi được GET và POST, nên sửa và ẩn dùng POST tới đường dẫn có động từ
(`/edit`, `/archive`). Mọi thao tác đều chạy được khi không có JavaScript; `in-place.js` lấy chính
các trang này để mở ngay tại chỗ.
"""

from datetime import date, datetime, timedelta
from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Query, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from pydantic import ValidationError
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.clock import as_utc
from stoa_keep.core.money import Money, MoneyError, format_amount
from stoa_keep.core.users import User, has_day_started, logical_today_for
from stoa_keep.core.vietnamese_dates import format_date, parse_date
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.ledger import month_ledger, search_expenses
from stoa_keep.modules.expenses.models import Expense, ExpenseCategory
from stoa_keep.modules.expenses.pace_chart import build_pace_chart
from stoa_keep.modules.expenses.quick_entry import (
    QuickEntryError,
    draft_from_line,
    frequent_expenses,
)
from stoa_keep.modules.expenses.schemas import NOTE_MAX_LENGTH, CategoryInput
from stoa_keep.modules.expenses.templating import templates

router = APIRouter(prefix="/expenses", tags=["expenses"])

CATEGORY_NAME_RULE = "Tên danh mục cần từ 1 đến 50 ký tự."


def _categories_page(
    request: Request,
    session: Session,
    user_id: int,
    error: str | None = None,
    typed_name: str = "",
    chosen_icon: str | None = None,
    edited_id: int | None = None,
    status: int = 200,
) -> HTMLResponse:
    """`error` hiện dưới ô tên của danh mục `edited_id` đang sửa, hoặc của form thêm mới."""
    return templates.TemplateResponse(
        request,
        "expenses/categories.html",
        {
            "categories": service.list_categories(session, user_id, include_archived=True),
            "expense_counts": service.count_expenses_by_category(session, user_id),
            "error": error,
            "typed_name": typed_name,
            "chosen_icon": chosen_icon,
            "edited_id": edited_id,
        },
        status_code=status,
    )


def _parse_category_name(name: str) -> str:
    return CategoryInput(name=name).name


def _category_name_error(name: str, error: ValueError) -> str:
    if not name.strip():
        return "Bạn chưa nhập tên danh mục."
    return CATEGORY_NAME_RULE if isinstance(error, ValidationError) else f"{error}."


@router.get("/categories", response_class=HTMLResponse)
def categories_page(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    return _categories_page(request, session, user.id)


@router.post("/categories")
def create_category(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
    icon: Annotated[str, Form()] = "tag",
) -> Response:
    try:
        service.create_category(session, user.id, _parse_category_name(name), icon)
    except (ValidationError, service.ExpenseError) as error:
        message = _category_name_error(name, error)
        return _categories_page(request, session, user.id, message, name, icon, status=400)
    return RedirectResponse("/expenses/categories", status_code=303)


@router.post("/categories/{category_id}/edit")
def edit_category(
    request: Request,
    category_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
    icon: Annotated[str | None, Form()] = None,
) -> Response:
    try:
        service.update_category(session, user.id, category_id, _parse_category_name(name), icon)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404) from error
    except (ValidationError, service.ExpenseError) as error:
        message = _category_name_error(name, error)
        return _categories_page(
            request, session, user.id, message, name, icon, category_id, status=400
        )
    return RedirectResponse("/expenses/categories", status_code=303)


@router.post("/categories/{category_id}/archive")
def archive_category(
    category_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    return _set_archived(session, user.id, category_id, archived=True)


@router.post("/categories/{category_id}/unarchive")
def unarchive_category(
    category_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    return _set_archived(session, user.id, category_id, archived=False)


def _set_archived(
    session: Session, user_id: int, category_id: int, archived: bool
) -> RedirectResponse:
    try:
        service.set_category_archived(session, user_id, category_id, archived)
    except service.CategoryNotFoundError as error:
        raise HTTPException(status_code=404) from error
    except service.FallbackCategoryError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return RedirectResponse("/expenses/categories", status_code=303)


def _delete_category_page(
    request: Request,
    session: Session,
    user_id: int,
    category_id: int,
    error: str | None = None,
    status: int = 200,
) -> HTMLResponse:
    try:
        category = service.get_editable_category(session, user_id, category_id)
    except service.CategoryNotFoundError as not_found:
        raise HTTPException(status_code=404) from not_found
    except service.BuiltinCategoryError as builtin:
        raise HTTPException(status_code=400, detail=str(builtin)) from builtin
    counts = service.count_expenses_by_category(session, user_id)
    return templates.TemplateResponse(
        request,
        "expenses/category_delete.html",
        {
            "category": category,
            "expense_count": counts.get(category_id, 0),
            "replacements": service.list_replacement_categories(session, user_id, category_id),
            "error": error,
        },
        status_code=status,
    )


@router.get("/categories/{category_id}/delete", response_class=HTMLResponse)
def delete_category_page(
    request: Request, category_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Hỏi lại trước khi xóa. Danh mục còn khoản chi thì gợi ý ẩn đi, hoặc chọn nơi chuyển tới."""
    return _delete_category_page(request, session, user.id, category_id)


@router.post("/categories/{category_id}/delete")
def delete_category(
    request: Request,
    category_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    replacement_id: Annotated[str, Form()] = "",
) -> Response:
    try:
        service.delete_category(
            session,
            user.id,
            category_id,
            int(replacement_id) if replacement_id.isdigit() else None,
        )
    except service.ExpenseError as error:
        # Danh mục không tồn tại hoặc là loại có sẵn thì hàm dựng trang tự trả mã lỗi
        return _delete_category_page(
            request, session, user.id, category_id, f"{error}.", status=400
        )
    return RedirectResponse("/expenses/categories", status_code=303)


# ---------- Khoản chi ----------


class ExpenseFormError(ValueError):
    """Các ô chưa hợp lệ của form khoản chi, kèm thông báo cho từng ô."""

    def __init__(self, errors: dict[str, str]) -> None:
        super().__init__("Form khoản chi có ô chưa hợp lệ")
        self.errors = errors


def _draft_from_form(currency: str, form: dict[str, str]) -> service.ExpenseDraft:
    """Đổi chữ trong form thành `ExpenseDraft`; gom lỗi của mọi ô để báo cùng lúc."""
    errors = {}
    money: Money | None = None
    day: date | None = None
    try:
        money = Money.parse(form["amount"], currency)
    except MoneyError:
        errors["amount"] = (
            "Số tiền không hợp lệ. Ví dụ hợp lệ: 50000, 50.000 hoặc 50k."
            if form["amount"].strip()
            else "Bạn chưa nhập số tiền."
        )
    if not form["category_id"].isdigit():
        errors["category"] = "Hãy chọn một danh mục."
    if len(form["note"]) > NOTE_MAX_LENGTH:
        errors["note"] = f"Ghi chú tối đa {NOTE_MAX_LENGTH} ký tự."
    try:
        day = parse_date(form["spent_on"]) if form["spent_on"] else None
    except ValueError:
        errors["spent_on"] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026."
    if errors or money is None:
        raise ExpenseFormError(errors)
    return service.ExpenseDraft(
        category_id=int(form["category_id"]), amount=money, note=form["note"], spent_on=day
    )


def _expense_form_errors(error: ExpenseFormError | service.ExpenseError) -> dict[str, str]:
    """Lỗi từ service khi ghi hoặc sửa khoản chi đều là về danh mục đã chọn."""
    return error.errors if isinstance(error, ExpenseFormError) else {"category": f"{error}."}


def _categories_by_id(session: Session, user_id: int) -> dict[int, ExpenseCategory]:
    categories = service.list_categories(session, user_id, include_archived=True)
    return {category.id: category for category in categories}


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
    session: Session,
    user: User,
    month: date | None = None,
    category_id: int | None = None,
    query: str = "",
    form: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    status: int = 200,
) -> HTMLResponse:
    today = logical_today_for(user)
    query = query.strip()
    month = month or today.replace(day=1)
    summary = service.month_summary(session, user.id, month.year, month.month)
    previous = service.month_summary(
        session, user.id, summary.previous_month.year, summary.previous_month.month
    )
    categories = service.list_categories(session, user.id, include_archived=True)
    statistics = service.month_statistics(
        summary, previous, categories, user.default_currency, today
    )
    categories_by_id = {category.id: category for category in categories}
    if category_id is not None and category_id not in categories_by_id:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        request,
        "expenses/index.html",
        {
            "today": today,
            "categories": [category for category in categories if not category.is_archived],
            "categories_by_id": categories_by_id,
            "summary": summary,
            "previous": previous,
            "statistics": statistics,
            "chart": build_pace_chart(
                statistics, day_count=(summary.next_month - summary.first_day).days
            ),
            "ledger": search_expenses(session, user.id, query)
            if query
            else month_ledger(summary, category_id),
            "query": query,
            "chosen_category": categories_by_id.get(category_id) if category_id else None,
            "frequent_expenses": frequent_expenses(session, user, today),
            "today_totals": service.spending_between(
                session, user, today, today + timedelta(days=1)
            ),
            "zero": Money.zero(user.default_currency),
            "expense_money": service.expense_money,
            "form": form or {},
            "errors": errors or {},
        },
        status_code=status,
    )


@router.get("", response_class=HTMLResponse)
def expenses_page(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    month: str | None = None,
    category: int | None = None,
    q: Annotated[str, Query(max_length=100)] = "",
    line: Annotated[str, Query(max_length=NOTE_MAX_LENGTH)] = "",
) -> HTMLResponse:
    """Ô gõ nhanh và sổ của một tháng. `category` chỉ xem một danh mục, `q` tìm ở mọi tháng, `line`
    điền sẵn một khoản hay ghi vào ô gõ."""
    first_day = _parse_month(month, logical_today_for(user))
    return _expenses_page(request, session, user, first_day, category, q, form={"line": line})


def _day_expenses(
    request: Request, session: Session, user: User, day: date, template_name: str
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        template_name,
        {
            "summary": service.day_summary(session, user.id, day),
            "today": logical_today_for(user),
            "zero": Money.zero(user.default_currency),
            "categories_by_id": _categories_by_id(session, user.id),
            "expense_money": service.expense_money,
        },
    )


@router.get("/day/{day}", response_class=HTMLResponse)
def expenses_day_page(
    request: Request, day: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    return _day_expenses(request, session, user, day, "expenses/day.html")


@router.get("/partials/daily-summary", response_class=HTMLResponse)
def daily_summary(
    request: Request, date: date, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Mục chi tiêu trên trang tổng kết cuối ngày."""
    if not has_day_started(user, date):
        raise HTTPException(status_code=404)
    return _day_expenses(request, session, user, date, "expenses/_daily_summary.html")


def _draft_from_line_form(
    session: Session, user: User, form: dict[str, str]
) -> service.ExpenseDraft:
    """Đọc dòng gõ, cùng danh mục và ngày nếu người dùng tự chọn; gom lỗi của mọi ô."""
    errors = {}
    day: date | None = None
    if len(form["line"]) > NOTE_MAX_LENGTH:
        errors["line"] = f"Dòng này dài quá {NOTE_MAX_LENGTH} ký tự."
    if form["category_id"] and not form["category_id"].isdigit():
        errors["category"] = "Hãy chọn một danh mục."
    try:
        day = parse_date(form["spent_on"]) if form["spent_on"] else None
    except ValueError:
        errors["spent_on"] = "Ngày chưa đúng. Viết theo kiểu 22/12/2026."
    if errors:
        raise ExpenseFormError(errors)
    try:
        return draft_from_line(
            session, user, form["line"], int(form["category_id"] or 0) or None, day
        )
    except QuickEntryError as error:
        raise ExpenseFormError({"line": f"{error}."}) from error


@router.post("/partials/quick-entry", response_class=HTMLResponse)
def quick_entry_preview(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    line: Annotated[str, Form()] = "",
    category_id: Annotated[str, Form()] = "",
    spent_on: Annotated[str, Form()] = "",
) -> HTMLResponse:
    """Dòng đang gõ sẽ được ghi thành gì. Là POST để ghi chú không nằm trên đường dẫn."""
    draft: service.ExpenseDraft | None = None
    problem = ""
    if line.strip():
        form = {"line": line, "category_id": category_id, "spent_on": spent_on}
        try:
            draft = _draft_from_line_form(session, user, form)
        except ExpenseFormError as error:
            problem = next(iter(error.errors.values()))
    categories = _categories_by_id(session, user.id)
    if draft and draft.category_id not in categories:
        raise HTTPException(status_code=404)
    return templates.TemplateResponse(
        request,
        "expenses/_quick_entry_preview.html",
        {
            "draft": draft,
            "problem": problem,
            "category": categories[draft.category_id] if draft else None,
            "today": logical_today_for(user),
        },
    )


@router.post("")
def create_expense(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    line: Annotated[str, Form()] = "",
    category_id: Annotated[str, Form()] = "",
    spent_on: Annotated[str, Form()] = "",
) -> Response:
    """Ghi khoản chi từ một dòng gõ. Bỏ trống `category_id` hay `spent_on` thì app tự hiểu."""
    form = {"line": line, "category_id": category_id, "spent_on": spent_on}
    try:
        service.create_expense(session, user, _draft_from_line_form(session, user, form))
    except (ExpenseFormError, service.ExpenseError) as error:
        errors = _expense_form_errors(error)
        return _expenses_page(request, session, user, form=form, errors=errors, status=400)
    # Post/Redirect/Get: tải lại trang không gửi lại form, không ghi trùng khoản chi
    return RedirectResponse("/expenses", status_code=303)


@router.post("/restore")
def restore_expense(
    user: CurrentUser,
    session: DatabaseSession,
    amount: Annotated[str, Form()],
    currency: Annotated[str, Form()],
    category_id: Annotated[str, Form()],
    spent_on: Annotated[str, Form()],
    created_at: Annotated[datetime, Form()],
    note: Annotated[str, Form()] = "",
) -> RedirectResponse:
    """Hoàn tác việc xóa: trang gửi lại đúng những gì khoản chi vừa xóa đang có."""
    form = {"amount": amount, "category_id": category_id, "note": note, "spent_on": spent_on}
    try:
        draft = _draft_from_form(currency, form)
        service.restore_expense(session, user, draft, as_utc(created_at))
    except (ExpenseFormError, service.ExpenseError) as error:
        raise HTTPException(status_code=400, detail=str(error)) from error
    return RedirectResponse("/expenses", status_code=303)


def _get_expense_or_404(session: Session, user_id: int, expense_id: int) -> Expense:
    try:
        return service.get_expense(session, user_id, expense_id)
    except service.ExpenseNotFoundError as error:
        raise HTTPException(status_code=404) from error


def _edit_page(
    request: Request,
    session: Session,
    user: User,
    expense: Expense,
    form: dict[str, str] | None = None,
    errors: dict[str, str] | None = None,
    status: int = 200,
) -> HTMLResponse:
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
            "today": logical_today_for(user),
            "categories": categories,
            "form": form
            or {
                "amount": format_amount(money),
                "category_id": str(expense.category_id),
                "note": expense.note or "",
                "spent_on": format_date(expense.spent_on),
            },
            "money": money,
            "category_name": _categories_by_id(session, user.id)[expense.category_id].name,
            "errors": errors or {},
        },
        status_code=status,
    )


@router.get("/{expense_id}/edit", response_class=HTMLResponse)
def edit_expense_page(
    request: Request, expense_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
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
) -> Response:
    expense = _get_expense_or_404(session, user.id, expense_id)
    form = {"amount": amount, "category_id": category_id, "note": note, "spent_on": spent_on}
    if not spent_on:
        # Lúc sửa, để trống không có nghĩa là "hôm nay" như lúc ghi mới
        errors = {"spent_on": "Bạn chưa chọn ngày."}
        return _edit_page(request, session, user, expense, form, errors, status=400)
    try:
        draft = _draft_from_form(user.default_currency, form)
        service.update_expense(session, user.id, expense.id, draft)
    except (ExpenseFormError, service.ExpenseError) as error:
        errors = _expense_form_errors(error)
        return _edit_page(request, session, user, expense, form, errors, status=400)
    return RedirectResponse("/expenses", status_code=303)


@router.get("/{expense_id}/delete", response_class=HTMLResponse)
def delete_expense_page(
    request: Request, expense_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Trang hỏi lại trước khi xóa, dùng khi trình duyệt không chạy JavaScript (EXP-02)."""
    expense = _get_expense_or_404(session, user.id, expense_id)
    return templates.TemplateResponse(
        request,
        "expenses/delete.html",
        {
            "expense": expense,
            "money": service.expense_money(expense),
            "category_name": _categories_by_id(session, user.id)[expense.category_id].name,
        },
    )


@router.post("/{expense_id}/delete")
def delete_expense(
    expense_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    try:
        service.delete_expense(session, user.id, expense_id)
    except service.ExpenseNotFoundError as error:
        raise HTTPException(status_code=404) from error
    return RedirectResponse("/expenses", status_code=303)

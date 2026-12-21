"""Route của module chi tiêu: chỉ đọc input, gọi service, chọn template. Không có logic nghiệp vụ.

Form HTML thường chỉ gửi được GET và POST, nên sửa và ẩn dùng POST tới đường dẫn có động từ
(`/rename`, `/archive`). Khi có HTMX (#18) có thể đổi sang PUT, DELETE như system design mục 7.
"""

from typing import Annotated

from fastapi import APIRouter, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse
from pydantic import ValidationError

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.schemas import CategoryInput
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

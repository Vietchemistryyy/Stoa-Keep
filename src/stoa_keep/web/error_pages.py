"""Trang lỗi bằng HTML cho người dùng trình duyệt; client gọi API vẫn nhận JSON như cũ."""

from http import HTTPStatus

from fastapi import FastAPI, Request
from fastapi.exception_handlers import (
    http_exception_handler,
    request_validation_exception_handler,
)
from fastapi.exceptions import RequestValidationError
from fastapi.responses import HTMLResponse, JSONResponse, Response
from starlette.exceptions import HTTPException

from stoa_keep.core.encryption import UnreadableContentError
from stoa_keep.web.templating import templates


def _wants_html(request: Request) -> bool:
    """Trình duyệt mở trang luôn gửi `Accept: text/html`; fetch, curl và client API thì không."""
    return "text/html" in request.headers.get("accept", "")


def _explain(error: HTTPException) -> str:
    """Câu do route viết thì giữ nguyên; câu tiếng Anh mặc định của Starlette thì thay."""
    if error.detail != HTTPStatus(error.status_code).phrase:
        return error.detail
    if error.status_code == 404:
        return "Có thể đường dẫn bị gõ nhầm, hoặc thứ bạn tìm đã được xóa."
    return "Hãy quay lại trang chủ rồi thử lại."


async def show_http_error(request: Request, error: HTTPException) -> Response:
    if not _wants_html(request):
        return await http_exception_handler(request, error)
    is_not_found = error.status_code == 404
    return templates.TemplateResponse(
        request,
        "error.html",
        {
            "title": "Không có trang này" if is_not_found else "Chưa làm được việc này",
            "message": _explain(error),
        },
        status_code=error.status_code,
        headers=error.headers,
    )


async def show_validation_error(request: Request, error: RequestValidationError) -> Response:
    """Đường dẫn sai kiểu, ví dụ `/expenses/day/hom-qua`, với người dùng cũng là không có trang."""
    if not _wants_html(request):
        return await request_validation_exception_handler(request, error)
    return await show_http_error(request, HTTPException(status_code=404))


async def show_unreadable_content(request: Request, error: UnreadableContentError) -> Response:
    return await show_http_error(request, HTTPException(status_code=503, detail=str(error)))


async def show_server_error(request: Request, error: Exception) -> Response:
    """Không nêu chi tiết lỗi. Starlette ném lại lỗi sau khi trả trang, nên uvicorn vẫn ghi log.

    Dựng thẳng từ template, không qua `TemplateResponse`: hàm đó đọc chủ đề cảnh nền từ database,
    mà database hỏng lại là nguyên nhân hay gặp nhất của lỗi 500.
    """
    if not _wants_html(request):
        return JSONResponse({"detail": "Internal Server Error"}, status_code=500)
    page = templates.env.get_template("error.html").render(
        request=request,
        title="Có lỗi ở phía máy chủ",
        message="Không phải lỗi của bạn. Hãy thử lại sau ít phút.",
    )
    return HTMLResponse(page, status_code=500)


def register_error_pages(app: FastAPI) -> None:
    app.exception_handler(HTTPException)(show_http_error)
    app.exception_handler(RequestValidationError)(show_validation_error)
    app.exception_handler(UnreadableContentError)(show_unreadable_content)
    app.exception_handler(Exception)(show_server_error)

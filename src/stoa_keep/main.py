"""Điểm vào của web app: tạo FastAPI app và gắn các router."""

from urllib.parse import quote

from fastapi import FastAPI, Request
from fastapi.responses import RedirectResponse, Response
from fastapi.staticfiles import StaticFiles
from starlette.types import Scope

from stoa_keep import __version__
from stoa_keep.core import health
from stoa_keep.core.auth import LoginRequiredError, PasswordChangeRequiredError
from stoa_keep.core.config import get_settings
from stoa_keep.core.daily_review import register_section
from stoa_keep.core.data_export import register_export_table
from stoa_keep.core.home_cards import register_home_card
from stoa_keep.core.journey import register_journey_figure
from stoa_keep.core.notifications import register_notification_source
from stoa_keep.core.users import register_user_created_hook
from stoa_keep.core.web_security import SecuredApp
from stoa_keep.modules.expenses import export as expenses_export
from stoa_keep.modules.expenses import router as expenses_router
from stoa_keep.modules.expenses import service as expenses_service
from stoa_keep.modules.feedback import export as feedback_export
from stoa_keep.modules.feedback import router as feedback_router
from stoa_keep.modules.feedback import service as feedback_service
from stoa_keep.modules.groups import conversations as groups_conversations
from stoa_keep.modules.groups import export as groups_export
from stoa_keep.modules.groups import friends as groups_friends
from stoa_keep.modules.groups import router as groups_router
from stoa_keep.modules.reflection import export as reflection_export
from stoa_keep.modules.reflection import router as reflection_router
from stoa_keep.modules.reflection import service as reflection_service
from stoa_keep.modules.schedule import event_router as schedule_event_router
from stoa_keep.modules.schedule import event_service as schedule_event_service
from stoa_keep.modules.schedule import export as schedule_export
from stoa_keep.modules.schedule import router as schedule_router
from stoa_keep.modules.schedule import service as schedule_service
from stoa_keep.web import (
    account_codes,
    admin,
    admin_scenes,
    auth,
    data_export,
    error_pages,
    google_login,
    notifications,
    pages,
    profile,
    review,
)
from stoa_keep.web.templating import WEB_DIR


def register_module_hooks() -> None:
    """Đăng ký hook của các module vào `core` (ví dụ tạo dữ liệu mặc định khi tạo user).

    Gọi cả khi chạy web lẫn khi chạy lệnh dòng lệnh, để hai đường tạo user cho cùng kết quả.
    """
    register_user_created_hook(expenses_service.create_default_categories)
    register_home_card(expenses_service.home_card)
    register_home_card(reflection_service.home_card)
    register_home_card(schedule_service.home_card)
    register_home_card(groups_conversations.home_card)
    register_journey_figure(reflection_service.journey_figure)
    register_journey_figure(schedule_service.journey_figure)
    register_journey_figure(expenses_service.journey_figure)
    register_notification_source(groups_conversations.unread_notifications)
    register_notification_source(groups_friends.request_notifications)
    register_notification_source(feedback_service.waiting_notifications)
    register_notification_source(feedback_service.result_notifications)
    for section in (
        expenses_service.REVIEW_SECTION,
        *schedule_service.REVIEW_SECTIONS,
        schedule_event_service.REVIEW_SECTION,
        reflection_service.REVIEW_SECTION,
    ):
        register_section(section)
    for table in (
        *expenses_export.EXPORT_TABLES,
        *reflection_export.EXPORT_TABLES,
        *schedule_export.EXPORT_TABLES,
        *groups_export.EXPORT_TABLES,
        *feedback_export.EXPORT_TABLES,
    ):
        register_export_table(table)


async def redirect_to_login(request: Request, error: LoginRequiredError) -> RedirectResponse:
    """Chưa đăng nhập: chuyển về /login, nhớ trang đang muốn vào để quay lại sau khi đăng nhập."""
    return RedirectResponse(f"/login?next={quote(error.next_path)}", status_code=303)


async def redirect_to_password_change(
    request: Request, error: PasswordChangeRequiredError
) -> RedirectResponse:
    return RedirectResponse("/password", status_code=303)


class RevalidatedStaticFiles(StaticFiles):
    """File CSS, JavaScript mà trình duyệt phải hỏi lại máy chủ trước khi dùng bản đã lưu.

    Thiếu `Cache-Control` thì trình duyệt tự đoán thời hạn, và sau khi deploy có thể ghép HTML mới
    với script cũ. File chưa đổi thì máy chủ chỉ trả 304, không gửi lại nội dung.
    """

    async def get_response(self, path: str, scope: Scope) -> Response:
        response = await super().get_response(path, scope)
        response.headers["Cache-Control"] = "no-cache"
        return response


def create_app() -> FastAPI:
    settings = get_settings()
    register_module_hooks()
    app = SecuredApp(
        settings,
        title=settings.app_name,
        version=__version__,
        # Trang tài liệu API chỉ có ở máy local. Server nào cũng mở ra internet, kể cả staging
        docs_url="/docs" if settings.is_local else None,
        redoc_url=None,
        openapi_url="/openapi.json" if settings.is_local else None,
    )
    app.mount("/static", RevalidatedStaticFiles(directory=WEB_DIR / "static"), name="static")
    app.exception_handler(LoginRequiredError)(redirect_to_login)
    app.exception_handler(PasswordChangeRequiredError)(redirect_to_password_change)
    app.include_router(health.router)
    app.include_router(auth.router)
    app.include_router(account_codes.router)
    app.include_router(google_login.router)
    app.include_router(pages.router)
    app.include_router(notifications.router)
    app.include_router(profile.router)
    app.include_router(data_export.router)
    app.include_router(review.router)
    app.include_router(admin.router)
    app.include_router(admin_scenes.router)
    # Router của các module nghiệp vụ (stoa_keep.modules.*) đăng ký tại đây.
    app.include_router(expenses_router.router)
    app.include_router(feedback_router.router)
    app.include_router(reflection_router.router)
    app.include_router(schedule_router.router)
    app.include_router(schedule_event_router.router)
    app.include_router(groups_router.router)
    error_pages.register_error_pages(app)
    return app


app = create_app()

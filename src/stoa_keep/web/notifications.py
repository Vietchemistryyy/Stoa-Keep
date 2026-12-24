"""Mảnh HTML của chuông thông báo, để trình duyệt hỏi lại khi trang đang mở."""

from fastapi import APIRouter, Request
from fastapi.responses import HTMLResponse, Response

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.notifications import list_notifications
from stoa_keep.web.templating import notifications_version, templates

router = APIRouter()


@router.get("/partials/notifications", response_class=HTMLResponse)
def notifications_partial(
    request: Request, user: CurrentUser, session: DatabaseSession, version: str = ""
) -> Response:
    """Trả 204 khi trình duyệt đang hiện đúng `version` mới nhất, để không phải dựng HTML."""
    notifications = list_notifications(session, user)
    if notifications_version(notifications) == version:
        return Response(status_code=204)
    return templates.TemplateResponse(
        request, "_notifications.html", {"notifications": notifications}
    )

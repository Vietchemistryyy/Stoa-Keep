"""Chuông thông báo, và việc bật tắt thông báo ngoài trang của từng trình duyệt (ADR-0020, 0027)."""

from pathlib import Path
from typing import Annotated, Literal

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request
from fastapi.responses import (
    FileResponse,
    HTMLResponse,
    PlainTextResponse,
    RedirectResponse,
    Response,
)

from stoa_keep.core.auth import SESSION_COOKIE_NAME, CurrentUser, DatabaseSession
from stoa_keep.core.notifications import current_change_marker, list_notifications
from stoa_keep.core.push import (
    InvalidPushDeviceError,
    PushMessage,
    pause_push,
    remove_push_device,
    save_push_device,
    send_push,
)
from stoa_keep.core.sessions import record_activity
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


@router.get("/notifications/change-marker", response_class=PlainTextResponse)
def change_marker() -> str:
    """Trang hỏi đều đặn. Không kiểm tra đăng nhập, vì việc đó phải đọc database."""
    return current_change_marker()


@router.post("/activity", status_code=204)
def note_activity(user: CurrentUser, session: DatabaseSession) -> None:
    """Trang gọi mỗi phút khi có người đang dùng, xem activity.js."""
    record_activity(session, user)


@router.get("/service-worker.js", include_in_schema=False)
def service_worker() -> FileResponse:
    """Script nhận thông báo khi trang đã đóng. Phải nằm ở gốc để có hiệu lực với mọi trang."""
    return FileResponse(
        Path(__file__).parent / "static" / "service-worker.js",
        media_type="text/javascript",
        headers={"Cache-Control": "no-cache"},
    )


@router.post("/notifications/device", status_code=204)
def register_device(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    endpoint: Annotated[str, Form()],
    public_key: Annotated[str, Form()],
    auth_secret: Annotated[str, Form()],
) -> None:
    try:
        save_push_device(
            session, request.cookies[SESSION_COOKIE_NAME], endpoint, public_key, auth_secret
        )
    except InvalidPushDeviceError as error:
        raise HTTPException(status_code=400, detail=str(error)) from error


@router.post("/notifications/device/remove", status_code=204)
def unregister_device(request: Request, user: CurrentUser, session: DatabaseSession) -> None:
    remove_push_device(session, request.cookies[SESSION_COOKIE_NAME])


@router.post("/notifications/test", status_code=204)
def send_test_notification(user: CurrentUser, background: BackgroundTasks) -> None:
    """Gửi thật qua dịch vụ của trình duyệt, để người dùng biết chắc thông báo tới được máy mình."""
    message = PushMessage(
        "test",
        "Thông báo đã bật",
        "Tin mới sẽ hiện như thế này.",
        "/profile#notifications",
        is_on_bell=False,
    )
    background.add_task(send_push, [user.id], message, ignores_pause=True)


@router.post("/notifications/choices")
def save_notification_choices(
    user: CurrentUser,
    session: DatabaseSession,
    plays_sound: Annotated[bool, Form()] = False,
    shows_preview: Annotated[bool, Form()] = False,
) -> RedirectResponse:
    user.plays_notification_sound = plays_sound
    user.shows_message_preview = shows_preview
    session.add(user)
    session.commit()
    return RedirectResponse("/profile#notifications", status_code=303)


@router.post("/notifications/pause")
def pause_notifications(
    user: CurrentUser,
    session: DatabaseSession,
    duration: Annotated[Literal["none", "hour", "morning"], Form()],
) -> RedirectResponse:
    pause_push(session, user, duration)
    return RedirectResponse("/profile#notifications", status_code=303)

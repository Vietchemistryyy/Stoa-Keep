"""Route của module góp ý: chỉ đọc input, gọi service, chọn template."""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, HTTPException, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentAdmin, CurrentUser, DatabaseSession
from stoa_keep.core.clock import as_utc, to_local
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User
from stoa_keep.modules.feedback import service
from stoa_keep.modules.feedback.schemas import FeedbackDraft, FeedbackKind
from stoa_keep.modules.feedback.templating import templates

router = APIRouter(tags=["feedback"])


def _feedback_page(
    request: Request,
    session: Session,
    user: User,
    kind: FeedbackKind = "idea",
    content: str = "",
    errors: dict[str, str] | None = None,
    status: int = 200,
) -> HTMLResponse:
    """`errors` là thông báo theo tên ô, khóa `form` nằm dưới nút gửi."""
    return templates.TemplateResponse(
        request,
        "feedback/index.html",
        {
            "sent_messages": service.list_sent_feedback(session, user.id),
            "kind": kind,
            "content": content,
            "errors": errors or {},
            "local_time": lambda moment: to_local(as_utc(moment), user.timezone),
        },
        status_code=status,
    )


@router.get("/feedback", response_class=HTMLResponse)
def feedback_page(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    service.mark_results_seen(session, user.id)
    return _feedback_page(request, session, user)


@router.post("/feedback")
def send_feedback(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    kind: Annotated[FeedbackKind, Form()] = "idea",
    content: Annotated[str, Form()] = "",
) -> Response:
    # Form gửi xuống dòng thành hai ký tự, còn `maxlength` của ô nhập chỉ đếm một
    content = content.replace("\r\n", "\n").strip()
    if not content or len(content) > 2000:
        problem = "Góp ý tối đa 2.000 ký tự." if content else "Bạn chưa viết góp ý."
        return _feedback_page(request, session, user, kind, content, {"content": problem}, 400)
    try:
        service.send_feedback(session, user.id, FeedbackDraft(kind=kind, content=content))
    except service.TooMuchFeedbackError as error:
        return _feedback_page(request, session, user, kind, content, {"form": str(error)}, 429)
    background.add_task(send_push, *service.new_feedback_push(session, user))
    return RedirectResponse("/feedback", status_code=303)


# ---------- Dành cho admin ----------


@router.get("/admin/feedback", response_class=HTMLResponse)
def feedback_inbox(request: Request, admin: CurrentAdmin, session: DatabaseSession) -> HTMLResponse:
    """Góp ý của mọi người, phần đang chờ đứng trước phần đã xử lý."""

    return templates.TemplateResponse(
        request,
        "feedback/inbox.html",
        {
            "waiting_count": service.count_waiting_feedback(session),
            "waiting": service.list_feedback_with_senders(session, is_handled=False),
            "handled": service.list_feedback_with_senders(session, is_handled=True),
            "local_time": lambda moment: to_local(as_utc(moment), admin.timezone),
        },
    )


@router.get("/feedback/partials/waiting-count", response_class=HTMLResponse)
def waiting_count(request: Request, admin: CurrentAdmin, session: DatabaseSession) -> HTMLResponse:
    """Câu báo số góp ý đang chờ trên trang quản trị."""
    return templates.TemplateResponse(
        request,
        "feedback/_waiting_count.html",
        {"waiting_count": service.count_waiting_feedback(session)},
    )


@router.post("/admin/feedback/{feedback_id}/handled")
def set_feedback_handled(
    feedback_id: int,
    admin: CurrentAdmin,
    session: DatabaseSession,
    background: BackgroundTasks,
    is_handled: Annotated[bool, Form()],
) -> RedirectResponse:
    try:
        message = service.set_feedback_handled(session, admin, feedback_id, is_handled)
    except service.FeedbackNotFoundError as error:
        raise HTTPException(status_code=404) from error
    background.add_task(send_push, *service.feedback_result_push(message))
    return RedirectResponse("/admin/feedback", status_code=303)

"""Route của module nhóm: chỉ đọc input, gọi service, chọn template.

Mọi route đều kiểm tra người gọi có trong nhóm không, qua service. Người ngoài nhận 404 (ADR-0016).
"""

from collections.abc import Iterator
from html import escape
from typing import Annotated, Literal

from fastapi import (
    APIRouter,
    BackgroundTasks,
    Depends,
    Form,
    HTTPException,
    Query,
    Request,
    UploadFile,
)
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.login_throttle import LoginThrottle
from stoa_keep.core.people import find_people, list_people
from stoa_keep.core.people_search_limit import is_email_search_paused
from stoa_keep.core.push import QuietDuration, body_for, send_push
from stoa_keep.core.users import User
from stoa_keep.modules.groups import (
    conversations,
    expense_router,
    expense_service,
    friend_router,
    friends,
    history,
    person_cards,
    seen,
    service,
)
from stoa_keep.modules.groups.blocks import block_status, list_ids_in_blocks
from stoa_keep.modules.groups.link_preview_jobs import queue_link_preview
from stoa_keep.modules.groups.page_context import chat_list_context, message_context
from stoa_keep.modules.groups.presence import list_presence
from stoa_keep.modules.groups.pushes import (
    added_to_group_push,
    new_message_alert,
    new_message_pushes,
)
from stoa_keep.modules.groups.templating import templates


def translate_group_errors() -> Iterator[None]:
    """Bọc mọi route của module: người ngoài nhóm nhận 404, không phải trưởng nhóm nhận 403.

    Nhờ vậy không route nào quên đổi lỗi, và không phải hỏi database thêm lần nào.
    """
    try:
        yield
    except (service.GroupLeadRequiredError, expense_service.ExpenseOwnerRequiredError) as error:
        raise HTTPException(status_code=403, detail=str(error)) from error
    except (
        service.GroupNotFoundError,
        service.MemberNotFoundError,
        service.MessageNotFoundError,
        service.EmojiNotFoundError,
        # Trang mở từ trước khi chặn vẫn còn nút cảm xúc: 404 thì được nhắc tải lại trang
        service.DirectChatBlockedError,
        expense_service.GroupExpenseNotFoundError,
        friends.FriendshipNotFoundError,
        friends.BlockNotFoundError,
    ) as error:
        raise HTTPException(status_code=404) from error


router = APIRouter(
    prefix="/groups", tags=["groups"], dependencies=[Depends(translate_group_errors)]
)
router.include_router(expense_router.router)
# Trước các route `/{group_id}`, để `/friends` không bị đọc thành id của nhóm
router.include_router(friend_router.router)

# Đếm số lần thêm một email không có tài khoản, theo id của user: không dò được ai đang dùng app
member_lookup_throttle = LoginThrottle(max_failures=20)


def _groups_page(
    request: Request,
    session: Session,
    user: User,
    find: str = "",
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/groups.html",
        {
            "last_opened_id": conversations.last_opened_id(session, user.id),
            **chat_list_context(session, user, find),
        },
    )


def _new_group_people_context(
    session: Session, user: User, person: str, chosen: list[int]
) -> dict[str, object]:
    """Biến mà `_people_choices.html` cần khi tạo nhóm: chưa gõ gì thì gợi ý bạn bè."""
    friend_list = friends.list_friendships(session, user.id).friends
    suggestions = (
        find_people(
            session,
            user.id,
            person,
            excluded_ids={user.id, *list_ids_in_blocks(session, user.id)},
        )
        if person.strip()
        else friend_list
    )
    return {
        "person": person,
        "chosen_people": list_people(session, chosen),
        "is_email_search_paused": bool(person) and is_email_search_paused(session, user.id),
        "suggestions": [found for found in suggestions if found.id not in chosen],
        "friend_ids": {friend.id for friend in friend_list},
    }


def _new_group_page(
    request: Request,
    session: Session,
    user: User,
    *,
    name: str = "",
    person: str = "",
    chosen: list[int] | None = None,
    name_error: str | None = None,
    person_error: str | None = None,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/new.html",
        {
            **chat_list_context(session, user),
            **_new_group_people_context(session, user, person, chosen or []),
            "name": name,
            "name_error": name_error,
            "person_error": person_error,
        },
        status_code=400 if name_error or person_error else 200,
    )


def _conversation_context(
    session: Session, user: User, group_id: int, before: int | None = None
) -> dict[str, object]:
    """Biến mà `_conversation.html` cần. Không có `before` thì đọc tin mới nhất và đánh dấu đọc."""
    if not before:
        conversations.note_opened(session, user.id, group_id)
    group = service.get_group(session, user.id, group_id)
    revision = group.last_revision
    members = service.list_members(session, user.id, group_id)
    is_direct = group.direct_key is not None
    # Đọc trước danh sách người xem: ai xem chen vào giữa thì lần hỏi sau vẫn báo
    seen_progress = seen.seen_progress(session, user.id, group_id)
    missed = None if before else conversations.find_missed_messages(session, user.id, group_id)
    return {
        "missed": missed,
        **({} if is_direct else expense_router.debt_context(session, user, group_id)),
        "group_id": group_id,
        "group_name": conversations.conversation_name(session, user.id, group),
        "is_direct": is_direct,
        "block_status": block_status(session, user.id, group.direct_key)
        if group.direct_key
        else "none",
        "member_count": len(members),
        "faces": conversations.list_faces(session, user.id, [group_id]).get(group_id, []),
        "group_avatar_version": conversations.list_group_avatar_versions(
            session, user.id, [group_id]
        ).get(group_id),
        "is_favorite": conversations.is_favorite(session, user.id, group_id),
        "mute_status": conversations.mute_status(session, user, group_id),
        "revision": revision,
        "seen_progress": seen_progress,
        "seen_people": seen.list_seen_by(session, user.id, group_id),
        "page": service.read_older_messages(session, user.id, group_id, before)
        if before
        else service.read_latest_messages(session, user.id, group_id, revision),
        "is_older_page": bool(before),
        "pinned_messages": service.list_pinned_messages(session, user.id, group_id),
        "emoji_choices": service.list_emoji(session),
        "mention_choices": []
        if group.direct_key
        else [
            "mọi người",
            *(member.name for member in members if member.user_id != user.id),
        ],
        **message_context(user),
    }


def _people_context(
    session: Session, user: User, group_id: int, person: str, chosen: list[int]
) -> dict[str, object]:
    """Biến mà `_people_choices.html` cần: người đã chọn, rồi tới gợi ý cho chữ đang gõ."""
    suggestions = service.suggest_members(session, user.id, group_id, person)
    return {
        "person": person,
        "chosen_people": list_people(session, chosen),
        "is_email_search_paused": bool(person) and is_email_search_paused(session, user.id),
        "suggestions": [found for found in suggestions if found.id not in chosen],
    }


def _group_page(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    *,
    before: int | None = None,
    message: str = "",
    message_error: str | None = None,
    person: str = "",
    chosen: list[int] | None = None,
    person_error: str | None = None,
    new_name: str | None = None,
    name_error: str | None = None,
    avatar_error: str | None = None,
    reply_to: int | None = None,
    template: str = "groups/group.html",
) -> HTMLResponse:
    members = service.list_members(session, user.id, group_id)
    conversation = _conversation_context(session, user, group_id, before)
    is_lead = members[0].user_id == user.id and not conversation["is_direct"]
    return templates.TemplateResponse(
        request,
        template,
        {
            **conversation,
            # Sau phần trên, để cuộc đang mở đã được đánh dấu đã đọc
            **chat_list_context(session, user, current_id=group_id),
            "members": members,
            "viewer_id": user.id,
            "is_lead": is_lead,
            **(_people_context(session, user, group_id, person, chosen or []) if is_lead else {}),
            "message": message,
            "message_error": message_error,
            "replied_message": service.get_message_view(session, user.id, group_id, reply_to)
            if reply_to
            else None,
            "person_error": person_error,
            "new_name": conversation["group_name"] if new_name is None else new_name,
            "name_error": name_error,
            "avatar_error": avatar_error,
        },
        status_code=400 if message_error or person_error or name_error or avatar_error else 200,
    )


def _emoji_page(
    request: Request, session: Session, user: User, name: str = "", error: str | None = None
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/emoji.html",
        {
            "emoji_choices": service.list_emoji(session),
            "viewer_id": user.id,
            "is_admin": user.is_admin,
            "name": name,
            "error": error,
        },
        status_code=400 if error else 200,
    )


def _file_content(file: UploadFile | None) -> bytes | None:
    """Không chọn file thì trình duyệt vẫn gửi một file không tên, không nội dung."""
    return file.file.read() if file and file.filename else None


def _changes_partial(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    after: int,
    known_seen_progress: int | None = None,
) -> Response:
    """Các tin đã đổi sau `after`; không có thì ai vừa xem thêm; không có cả hai thì 204.

    Không có `known_seen_progress` thì không báo riêng lượt xem.
    """
    group = service.get_group(session, user.id, group_id)
    changes = service.list_changes(session, user.id, group_id, after)
    seen_progress = seen.seen_progress(session, user.id, group_id)
    if changes is None:
        if known_seen_progress in (None, seen_progress):
            return Response(status_code=204)
        return templates.TemplateResponse(
            request,
            "groups/_seen_changes.html",
            {
                "seen_progress": seen_progress,
                "seen_people": seen.list_seen_by(session, user.id, group_id),
            },
            # Không đụng tới danh sách tin, để trang không tưởng là vừa có tin mới
            headers={"HX-Retarget": "#seen-cursor", "HX-Reswap": "outerHTML"},
        )
    return templates.TemplateResponse(
        request,
        "groups/_message_changes.html",
        {
            "group_id": group_id,
            "group_name": conversations.conversation_name(session, user.id, group),
            "is_direct": group.direct_key is not None,
            "faces": conversations.list_faces(session, user.id, [group_id]).get(group_id, []),
            "group_avatar_version": conversations.list_group_avatar_versions(
                session, user.id, [group_id]
            ).get(group_id),
            "changes": changes,
            "seen_progress": seen_progress,
            "seen_people": seen.list_seen_by(session, user.id, group_id),
            "pinned_messages": service.list_pinned_messages(session, user.id, group_id),
            **message_context(user),
        },
        # Dải số nợ và bảng chi tiêu đang mở nghe sự kiện này để lấy số mới
        headers={"HX-Trigger": "expenses-changed"}
        if any(message.is_about_expense for message in changes.new_messages)
        else None,
    )


@router.get("", response_class=HTMLResponse)
def groups_page(
    request: Request, user: CurrentUser, session: DatabaseSession, find: str = ""
) -> HTMLResponse:
    return _groups_page(request, session, user, find=find)


@router.post("")
def create_group(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    name: Annotated[str, Form()] = "",
    person: Annotated[str, Form()] = "",
    chosen: Annotated[list[int] | None, Form()] = None,
) -> Response:
    """`chosen` là những người được chọn; `person` là chữ còn trong ô tìm."""
    chosen = chosen or []

    def page_with_problem(
        name_error: str | None = None, person_error: str | None = None
    ) -> HTMLResponse:
        return _new_group_page(
            request,
            session,
            user,
            name=name,
            person=person,
            chosen=chosen,
            name_error=name_error,
            person_error=person_error,
        )

    if person.strip() and not chosen:
        return page_with_problem(
            person_error="Bạn chưa chọn ai. Hãy chọn trong danh sách, hoặc xóa chữ ở ô này"
        )
    try:
        group = service.create_group(session, user.id, name, chosen)
    except service.InvalidGroupNameError as error:
        return page_with_problem(name_error=str(error))
    except service.MemberNotAddedError as error:
        return page_with_problem(person_error=str(error))
    if chosen:
        background.add_task(send_push, chosen, added_to_group_push(session, user, group.id))
    return RedirectResponse(f"/groups/{group.id}", status_code=303)


@router.get("/new", response_class=HTMLResponse)
def new_group_page(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    """Đặt tên nhóm và chọn người trên cùng một màn hình."""
    return _new_group_page(request, session, user)


@router.get("/avatars/{user_id}/{version}")
def member_avatar(
    user_id: int, version: str, user: CurrentUser, session: DatabaseSession
) -> Response:
    """Ảnh đại diện của người ở cùng cuộc trò chuyện. Đổi ảnh là đổi địa chỉ nên nhớ được lâu."""
    return Response(
        conversations.get_avatar(session, user.id, user_id, version),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.get("/window", response_class=HTMLResponse)
def detached_chat_window(
    request: Request, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Chat ở cửa sổ riêng của trình duyệt, vẫn còn khi trang chính bị thu nhỏ hoặc đóng."""
    return templates.TemplateResponse(
        request, "groups/window.html", {"in_window": True, **chat_list_context(session, user)}
    )


@router.post("/direct")
def open_direct_chat(
    user: CurrentUser, session: DatabaseSession, user_id: Annotated[int, Form()]
) -> RedirectResponse:
    """Mở cuộc chat riêng với một người, tạo mới nếu chưa có."""
    group_id = conversations.open_direct_chat(session, user.id, user_id)
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.get("/emoji", response_class=HTMLResponse)
def emoji_page(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    """Kho emoji chung (ADR-0040)."""
    return _emoji_page(request, session, user)


@router.post("/emoji")
def add_emoji(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
    image: UploadFile | None = None,
) -> Response:
    try:
        service.add_emoji(session, user.id, name, _file_content(image) or b"")
    except service.EmojiNotAddedError as error:
        return _emoji_page(request, session, user, name, str(error))
    return RedirectResponse("/groups/emoji", status_code=303)


@router.get("/emoji/{emoji_id}")
def emoji_image(emoji_id: int, user: CurrentUser, session: DatabaseSession) -> Response:
    """Hình của một emoji trong kho; không bao giờ đổi, như ảnh trong tin."""
    emoji = service.get_emoji(session, emoji_id)
    return Response(
        emoji.content,
        media_type=emoji.content_type,
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.post("/emoji/{emoji_id}/delete")
def delete_emoji(emoji_id: int, user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    service.delete_emoji(session, user, emoji_id)
    return RedirectResponse("/groups/emoji", status_code=303)


@router.get("/{group_id}", response_class=HTMLResponse)
def group_page(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    before: int | None = None,
    reply_to: int | None = None,
) -> HTMLResponse:
    """Cuộc trò chuyện và thành viên.

    `?before=120` xem các tin trước tin số 120, `?reply_to=120` mở sẵn ô viết để trả lời tin đó.
    """
    return _group_page(request, session, user, group_id, before=before, reply_to=reply_to)


@router.get("/{group_id}/info", response_class=HTMLResponse)
def group_info_page(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Thành viên và các mục khác của nhóm, cho màn hình không đủ chỗ cho cột thứ ba."""
    return _group_page(request, session, user, group_id, template="groups/info.html")


def _history_context(session: Session, user: User, group_id: int) -> dict[str, object]:
    """Biến chung của trang tìm tin và trang ảnh."""
    group = service.get_group(session, user.id, group_id)
    return {
        "group_id": group_id,
        "group_name": conversations.conversation_name(session, user.id, group),
        **chat_list_context(session, user, current_id=group_id),
        **message_context(user),
    }


@router.get("/{group_id}/search", response_class=HTMLResponse)
def search_messages(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    words: str = "",
    before: int | None = None,
) -> HTMLResponse:
    """Tìm tin trong cuộc trò chuyện; `before` để tìm tiếp các tin cũ hơn."""
    return templates.TemplateResponse(
        request,
        "groups/search.html",
        {
            "words": words,
            "results": history.search_messages(session, user.id, group_id, words, before),
            **_history_context(session, user, group_id),
        },
    )


@router.get("/{group_id}/photos", response_class=HTMLResponse)
def photos_page(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    before: int | None = None,
) -> HTMLResponse:
    """Ảnh và GIF đã gửi trong cuộc trò chuyện, mới nhất trước."""
    return templates.TemplateResponse(
        request,
        "groups/photos.html",
        {
            "page": history.list_photos(session, user.id, group_id, before),
            **_history_context(session, user, group_id),
        },
    )


@router.post("/{group_id}/favorite")
def toggle_favorite(group_id: int, user: CurrentUser, session: DatabaseSession) -> RedirectResponse:
    """Thêm vào hoặc bỏ khỏi mục Yêu thích khi không có JavaScript."""
    conversations.toggle_favorite(session, user.id, group_id)
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/name")
def rename_group(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    name: Annotated[str, Form()] = "",
) -> Response:
    try:
        service.rename_group(session, user.id, group_id, name)
    except service.InvalidGroupNameError as error:
        return _group_page(request, session, user, group_id, new_name=name, name_error=str(error))
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/avatar")
def change_group_avatar(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    avatar: UploadFile | None = None,
    remove_avatar: Annotated[bool, Form()] = False,
) -> Response:
    """Đặt hoặc gỡ ảnh nhóm. Có cả ảnh mới lẫn `remove_avatar` thì dùng ảnh mới."""
    image_file = _file_content(avatar)
    try:
        if image_file is None and not remove_avatar:
            raise service.InvalidGroupAvatarError("Bạn chưa chọn ảnh")
        service.change_group_avatar(session, user.id, group_id, image_file)
    except service.InvalidGroupAvatarError as error:
        return _group_page(request, session, user, group_id, avatar_error=str(error))
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.get("/{group_id}/avatar/{version}")
def group_avatar(
    group_id: int, version: str, user: CurrentUser, session: DatabaseSession
) -> Response:
    """Ảnh đại diện của nhóm. Đổi ảnh là đổi địa chỉ nên trình duyệt nhớ được lâu."""
    return Response(
        conversations.get_group_avatar(session, user.id, group_id, version),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.post("/{group_id}/mute")
def mute(
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    duration: Annotated[QuietDuration, Form()],
) -> RedirectResponse:
    """Tắt hoặc bật lại thông báo của cuộc trò chuyện khi không có JavaScript."""
    conversations.mute(session, user, group_id, duration)
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/members")
def add_members(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    person: Annotated[str, Form()] = "",
    chosen: Annotated[list[int] | None, Form()] = None,
    history: Annotated[Literal["none", "recent", "all"], Form()] = "none",
    days: Annotated[int, Form()] = 7,
) -> Response:
    """`chosen` là những người được chọn trong gợi ý. Chưa chọn ai thì `person` phải là cả email."""
    chosen = chosen or []

    def page_with_problem(problem: str) -> HTMLResponse:
        return _group_page(
            request, session, user, group_id, person=person, chosen=chosen, person_error=problem
        )

    if not chosen and "@" not in person:
        found = service.suggest_members(session, user.id, group_id, person)
        return page_with_problem(
            "Hãy chọn người trong danh sách gợi ý"
            if found
            else "Không tìm thấy ai có email hay tên này"
        )
    throttle_key = str(user.id)
    try:
        if not chosen:
            if member_lookup_throttle.is_locked(throttle_key):
                return page_with_problem("Bạn đã nhập sai quá nhiều email. Hãy thử lại sau 15 phút")
            chosen = [service.find_new_member_by_email(session, user.id, group_id, person)]
        shared_days = {"none": 0, "recent": days, "all": None}[history]
        service.add_members(session, user.id, group_id, chosen, shared_days)
    except service.UnknownEmailError as error:
        member_lookup_throttle.record_failure(throttle_key)
        return page_with_problem(str(error))
    except service.MemberNotAddedError as error:
        return page_with_problem(str(error))
    background.add_task(send_push, chosen, added_to_group_push(session, user, group_id))
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/members/{user_id}/remove")
def remove_member(
    group_id: int, user_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    """`user_id` là mình thì rời nhóm; là người khác thì chỉ trưởng nhóm làm được."""
    is_leaving = user_id == user.id
    service.remove_member(session, user.id, group_id, user_id)
    return RedirectResponse("/groups" if is_leaving else f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/lead")
def transfer_lead(
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    user_id: Annotated[int, Form()],
) -> RedirectResponse:
    """Trao vai trò trưởng nhóm cho `user_id`."""
    service.transfer_lead(session, user.id, group_id, user_id)
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.post("/{group_id}/messages")
def send_message(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    message: Annotated[str, Form()] = "",
    image: UploadFile | None = None,
    reply_to: Annotated[int | None, Form()] = None,
) -> Response:
    """Gửi khi không có JavaScript."""
    try:
        sent = service.send_message(
            session, user.id, group_id, message, _file_content(image), reply_to
        )
    except service.MessageNotSentError as error:
        return _group_page(
            request,
            session,
            user,
            group_id,
            message=message,
            message_error=str(error),
            reply_to=reply_to,
        )
    queue_link_preview(sent)
    for push in new_message_pushes(session, user, sent):
        background.add_task(send_push, *push)
    return RedirectResponse(f"/groups/{group_id}#message", status_code=303)


@router.post("/{group_id}/messages/{message_id}/delete")
def delete_message(
    group_id: int, message_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    service.delete_message(session, user.id, group_id, message_id)
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


@router.get("/{group_id}/images/{image_id}")
def group_image(
    group_id: int, image_id: int, user: CurrentUser, session: DatabaseSession
) -> Response:
    """Ảnh của một tin. Nội dung không bao giờ đổi nên trình duyệt chỉ cần tải một lần."""
    image = service.get_image(session, user.id, group_id, image_id)
    return Response(
        image.content,
        media_type=image.content_type,
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.get("/{group_id}/messages/{message_id}/link-image")
def link_preview_image(
    group_id: int, message_id: int, user: CurrentUser, session: DatabaseSession
) -> Response:
    """Ảnh trong thẻ xem trước. Tải từ app để trang ngoài không biết ai đang xem."""
    return Response(
        service.get_link_image(session, user.id, group_id, message_id),
        media_type="image/webp",
        headers={"Cache-Control": "private, max-age=31536000, immutable"},
    )


@router.post("/{group_id}/messages/{message_id}/reactions")
def toggle_reaction(
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    emoji: Annotated[str, Form()] = "",
) -> RedirectResponse:
    """Thả hoặc bỏ cảm xúc khi không có JavaScript."""
    service.toggle_reaction(session, user.id, group_id, message_id, emoji)
    return RedirectResponse(f"/groups/{group_id}#message-{message_id}", status_code=303)


@router.post("/{group_id}/messages/{message_id}/pin")
def toggle_pin(
    request: Request,
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
) -> Response:
    """Ghim hoặc bỏ ghim khi không có JavaScript, hoặc khi đang xem lại các tin cũ."""
    try:
        service.toggle_pin(session, user.id, group_id, message_id)
    except service.MessageNotPinnedError as error:
        return _group_page(request, session, user, group_id, message_error=str(error))
    return RedirectResponse(f"/groups/{group_id}", status_code=303)


# ---------- Mảnh HTML cho HTMX ----------


@router.get("/partials/window", response_class=HTMLResponse)
def chat_window_groups(
    request: Request, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Khung chat nhỏ lúc chọn cuộc trò chuyện."""
    return templates.TemplateResponse(
        request,
        "groups/_window_groups.html",
        {"in_window": True, **chat_list_context(session, user)},
    )


@router.get("/{group_id}/partials/alert", response_class=HTMLResponse)
def message_alert(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> Response:
    """Thẻ báo tin mới cho người đang ở trang khác. Không có gì cần báo thì trả 204."""
    alert = new_message_alert(session, user, group_id)
    if alert is None:
        return Response(status_code=204)
    return templates.TemplateResponse(
        request, "groups/_message_alert.html", {"alert": alert, "body": body_for(alert, user)}
    )


@router.get("/partials/missed", response_class=HTMLResponse)
def missed_messages_card(request: Request, user: CurrentUser, session: DatabaseSession) -> Response:
    """Thẻ gom các cuộc trò chuyện có tin bị bỏ lỡ, hiện khi vừa vào lại app.

    Cuộc nào không được báo tin mới (tạm im, đã tắt chuông) thì ở đây cũng không nhắc.
    """
    missed = [
        item
        for item in conversations.unread_notifications(session, user)
        if new_message_alert(session, user, int(item.key.removeprefix("group-")))
    ]
    if not missed:
        return Response(status_code=204)
    return templates.TemplateResponse(request, "groups/_missed_messages.html", {"missed": missed})


@router.get("/partials/list", response_class=HTMLResponse)
def chat_list_choices(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    find: str = "",
    current_id: int | None = None,
    in_window: bool = False,
) -> HTMLResponse:
    """Danh sách cuộc trò chuyện khi đang gõ ô tìm, hoặc khi có tin mới."""
    return templates.TemplateResponse(
        request,
        "groups/_chat_list_choices.html",
        {"in_window": in_window, **chat_list_context(session, user, find, current_id)},
    )


@router.get("/partials/people-for-new-group", response_class=HTMLResponse)
def people_for_new_group(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    person: str = "",
    chosen: Annotated[list[int] | None, Query()] = None,
) -> HTMLResponse:
    """Người để chọn khi đang gõ ở trang tạo nhóm."""
    return templates.TemplateResponse(
        request,
        "groups/_people_choices.html",
        _new_group_people_context(session, user, person, chosen or []),
    )


@router.get("/partials/presence", response_class=HTMLResponse)
def presence_updates(request: Request, user: CurrentUser, session: DatabaseSession) -> HTMLResponse:
    """Trạng thái hoạt động mới nhất, trang đang mở hỏi mỗi phút."""
    return templates.TemplateResponse(
        request,
        "groups/_presence_updates.html",
        {"presence_by_user": list_presence(session, user.id)},
    )


@router.post("/partials/direct", response_class=HTMLResponse)
def open_direct_chat_in_window(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    user_id: Annotated[int, Form()],
) -> HTMLResponse:
    """Mở chat riêng ngay trong khung chat nhỏ."""
    group_id = conversations.open_direct_chat(session, user.id, user_id)
    return chat_window_conversation(request, group_id, user, session)


@router.get("/{group_id}/partials/window", response_class=HTMLResponse)
def chat_window_conversation(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Khung chat nhỏ lúc đang ở trong một nhóm."""
    return templates.TemplateResponse(
        request,
        "groups/_window_conversation.html",
        {
            **_conversation_context(session, user, group_id),
            "in_window": True,
            "presence_by_user": list_presence(session, user.id),
        },
    )


@router.post("/{group_id}/partials/favorite", response_class=HTMLResponse)
def toggle_favorite_in_place(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/_favorite_button.html",
        {
            "group_id": group_id,
            "is_favorite": conversations.toggle_favorite(session, user.id, group_id),
        },
        headers={"HX-Trigger": "conversations-changed"},
    )


@router.post("/{group_id}/partials/mute", response_class=HTMLResponse)
def mute_in_place(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    duration: Annotated[QuietDuration, Form()],
) -> HTMLResponse:
    conversations.mute(session, user, group_id, duration)
    return templates.TemplateResponse(
        request,
        "groups/_mute_button.html",
        {
            "group_id": group_id,
            "mute_status": conversations.mute_status(session, user, group_id),
        },
    )


@router.get("/{group_id}/partials/mute-choices", response_class=HTMLResponse)
def mute_choices(
    request: Request, group_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Các mốc thời gian để chọn, hiện trong khung nổi cạnh nút tắt thông báo."""
    service.get_group(session, user.id, group_id)
    return templates.TemplateResponse(request, "groups/_mute_choices.html", {"group_id": group_id})


@router.post("/{group_id}/partials/messages/{message_id}/pin", response_class=HTMLResponse)
def toggle_pin_in_place(
    request: Request,
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    after: Annotated[int, Form()],
) -> Response:
    """Ghim hoặc bỏ ghim rồi trả mọi thay đổi sau `after`, như lúc gửi tin."""
    try:
        service.toggle_pin(session, user.id, group_id, message_id)
    except service.MessageNotPinnedError as error:
        return templates.TemplateResponse(
            request, "groups/_message_problem.html", {"message_error": str(error)}, status_code=400
        )
    return _changes_partial(request, session, user, group_id, after)


@router.get("/{group_id}/partials/people", response_class=HTMLResponse)
def people_choices(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    person: str = "",
    chosen: Annotated[list[int] | None, Query()] = None,
) -> HTMLResponse:
    """Gợi ý khi đang gõ tên để thêm vào nhóm; giữ lại những người đã chọn."""
    return templates.TemplateResponse(
        request,
        "groups/_people_choices.html",
        _people_context(session, user, group_id, person, chosen or []),
    )


@router.get("/{group_id}/partials/changes", response_class=HTMLResponse)
def message_changes(
    request: Request,
    group_id: int,
    after: int,
    user: CurrentUser,
    session: DatabaseSession,
    known_seen_progress: Annotated[int | None, Query(alias="seen")] = None,
) -> Response:
    """Tin mới, tin bị xóa, cảm xúc và người xem vừa đổi; 204 khi không có gì mới."""
    return _changes_partial(request, session, user, group_id, after, known_seen_progress)


@router.post("/{group_id}/partials/changes", response_class=HTMLResponse)
def send_message_in_place(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    after: Annotated[int, Form()],
    message: Annotated[str, Form()] = "",
    image: UploadFile | None = None,
    reply_to: Annotated[int | None, Form()] = None,
) -> Response:
    """Gửi tin rồi trả mọi thay đổi sau `after`, gồm tin vừa gửi và tin người khác gửi xen vào."""
    try:
        sent = service.send_message(
            session, user.id, group_id, message, _file_content(image), reply_to
        )
    except service.MessageNotSentError as error:
        return templates.TemplateResponse(
            request, "groups/_message_problem.html", {"message_error": str(error)}, status_code=400
        )
    queue_link_preview(sent)
    for push in new_message_pushes(session, user, sent):
        background.add_task(send_push, *push)
    return _changes_partial(request, session, user, group_id, after)


@router.post("/{group_id}/partials/messages/{message_id}/edit", response_class=HTMLResponse)
def edit_message(
    request: Request,
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    after: Annotated[int, Form()],
    message: Annotated[str, Form()] = "",
) -> Response:
    """Sửa tin của mình rồi trả mọi thay đổi sau `after`, như lúc gửi tin."""
    try:
        has_new_link = service.edit_message(session, user.id, group_id, message_id, message)
    except service.MessageNotEditedError as error:
        return templates.TemplateResponse(
            request, "groups/_message_problem.html", {"message_error": str(error)}, status_code=400
        )
    if has_new_link:
        queue_link_preview(service.get_message(session, user.id, group_id, message_id))
    return _changes_partial(request, session, user, group_id, after)


@router.post("/{group_id}/partials/messages/{message_id}/delete", response_class=HTMLResponse)
def delete_message_in_place(
    request: Request, group_id: int, message_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Xóa một tin rồi trả ô thu hồi để thay đúng chỗ đó, dùng được cả khi đang xem tin cũ."""
    return templates.TemplateResponse(
        request,
        "groups/_message.html",
        {
            "group_id": group_id,
            "message": service.delete_message(session, user.id, group_id, message_id),
            **message_context(user),
        },
    )


@router.post("/{group_id}/partials/messages/delete", response_class=HTMLResponse)
def delete_messages(
    request: Request,
    group_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    after: Annotated[int, Form()],
    message_ids: Annotated[list[int] | None, Form()] = None,
) -> Response:
    """Xóa các tin của mình đang được chọn rồi trả mọi thay đổi sau `after`."""
    service.delete_messages(session, user.id, group_id, message_ids or [])
    return _changes_partial(request, session, user, group_id, after)


@router.get("/{group_id}/partials/messages/{message_id}/forward", response_class=HTMLResponse)
def forward_choices(
    request: Request,
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    find: str = "",
) -> HTMLResponse:
    """Chọn nơi nhận tin chuyển tiếp: cuộc trò chuyện của mình, hoặc người khác trong app."""
    service.get_group(session, user.id, group_id)
    service.get_message(session, user.id, group_id, message_id)
    conversation_choices, people = conversations.find_conversations(session, user.id, find)
    return templates.TemplateResponse(
        request,
        "groups/_forward_card.html",
        {
            "group_id": group_id,
            "message_id": message_id,
            "conversations": conversation_choices,
            "people": people,
            "find": find,
            "is_email_search_paused": is_email_search_paused(session, user.id),
        },
    )


@router.post("/{group_id}/partials/messages/{message_id}/forward", response_class=HTMLResponse)
def forward_message(
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    to_group: Annotated[int | None, Form()] = None,
    to_user: Annotated[int | None, Form()] = None,
) -> Response:
    """`to_user` là gửi vào chat riêng với người đó, tạo mới nếu chưa có."""
    service.get_group(session, user.id, group_id)
    service.get_message(session, user.id, group_id, message_id)
    if to_user is not None:
        to_group = conversations.open_direct_chat(session, user.id, to_user)
    if to_group is None:
        raise HTTPException(status_code=422, detail="Chưa chọn nơi nhận")
    try:
        sent = service.forward_message(session, user.id, group_id, message_id, to_group)
    except service.MessageNotSentError as error:
        return HTMLResponse(escape(str(error)), status_code=400)
    for push in new_message_pushes(session, user, sent):
        background.add_task(send_push, *push)
    return Response(status_code=204)


@router.get("/{group_id}/partials/older-messages", response_class=HTMLResponse)
def older_messages(
    request: Request, group_id: int, before: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/_messages.html",
        {
            "group_id": group_id,
            "page": service.read_older_messages(session, user.id, group_id, before),
            "seen_people": seen.list_seen_by(session, user.id, group_id),
            **message_context(user),
        },
    )


@router.post("/{group_id}/partials/messages/{message_id}/reactions", response_class=HTMLResponse)
def toggle_reaction_in_place(
    request: Request,
    group_id: int,
    message_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    emoji: Annotated[str, Form()] = "",
) -> HTMLResponse:
    """Thả hoặc bỏ cảm xúc rồi trả phần cảm xúc của tin đó."""
    message = service.toggle_reaction(session, user.id, group_id, message_id, emoji)
    return templates.TemplateResponse(
        request, "groups/_reactions.html", {"group_id": group_id, "message": message}
    )


@router.get(
    "/{group_id}/partials/messages/{message_id}/reaction-people", response_class=HTMLResponse
)
def reaction_people(
    request: Request, group_id: int, message_id: int, user: CurrentUser, session: DatabaseSession
) -> HTMLResponse:
    """Ai đã thả cảm xúc vào một tin."""
    return templates.TemplateResponse(
        request,
        "groups/_reaction_people.html",
        {
            "group_id": group_id,
            "message_id": message_id,
            "reactions": person_cards.list_reaction_people(session, user.id, group_id, message_id),
        },
    )


def _person_card(
    request: Request,
    session: Session,
    user: User,
    group_id: int,
    person_id: int,
    in_window: bool,
    error: str | None = None,
) -> HTMLResponse:
    return templates.TemplateResponse(
        request,
        "groups/_person_card.html",
        {
            "group_id": group_id,
            "card": person_cards.get_person_card(session, user.id, group_id, person_id),
            "is_direct": service.get_group(session, user.id, group_id).direct_key is not None,
            "in_window": in_window,
            "presence_by_user": list_presence(session, user.id),
            "error": error,
        },
    )


@router.get("/{group_id}/partials/people/{user_id}", response_class=HTMLResponse)
def person_card(
    request: Request,
    group_id: int,
    user_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    in_window: bool = False,
) -> HTMLResponse:
    """Thẻ của một người trong cuộc trò chuyện, mở từ ảnh đại diện hoặc tên được nhắc."""
    return _person_card(request, session, user, group_id, user_id, in_window)


@router.post("/{group_id}/partials/people/{user_id}/friend", response_class=HTMLResponse)
def befriend_from_card(
    request: Request,
    group_id: int,
    user_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    in_window: Annotated[bool, Form()] = False,
) -> HTMLResponse:
    """Gửi lời mời kết bạn, hoặc đồng ý nếu người này đã mời mình, rồi trả thẻ mới."""
    person_cards.get_person_card(session, user.id, group_id, user_id)
    error = None
    try:
        is_accepted = friends.send_friend_request(session, user.id, user_id)
    except friends.FriendRequestNotSentError as problem:
        error = str(problem)
    else:
        friend_router.queue_friend_push(background, user, user_id, is_accepted)
    return _person_card(request, session, user, group_id, user_id, in_window, error)


def _after_block_change(
    request: Request, session: Session, user: User, group_id: int, person_id: int, in_window: bool
) -> Response:
    """Trong nhóm thì trả thẻ mới. Trong chat riêng ô viết cũng đổi nên tải lại cả cuộc chat."""
    if service.get_group(session, user.id, group_id).direct_key is None:
        return _person_card(request, session, user, group_id, person_id, in_window)
    if not in_window:
        return Response(headers={"HX-Refresh": "true"})
    conversation = chat_window_conversation(request, group_id, user, session)
    conversation.headers["HX-Retarget"] = "#chat-window-content"
    return conversation


@router.post("/{group_id}/partials/people/{user_id}/block", response_class=HTMLResponse)
def block_from_chat(
    request: Request,
    group_id: int,
    user_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    in_window: Annotated[bool, Form()] = False,
) -> Response:
    """Chặn từ thẻ cá nhân hoặc từ phần thông tin của chat riêng."""
    person_cards.get_person_card(session, user.id, group_id, user_id)
    friends.block_person(session, user.id, user_id)
    return _after_block_change(request, session, user, group_id, user_id, in_window)


@router.post("/{group_id}/partials/people/{user_id}/unblock", response_class=HTMLResponse)
def unblock_from_chat(
    request: Request,
    group_id: int,
    user_id: int,
    user: CurrentUser,
    session: DatabaseSession,
    in_window: Annotated[bool, Form()] = False,
) -> Response:
    person_cards.get_person_card(session, user.id, group_id, user_id)
    friends.unblock_person(session, user.id, user_id)
    return _after_block_change(request, session, user, group_id, user_id, in_window)

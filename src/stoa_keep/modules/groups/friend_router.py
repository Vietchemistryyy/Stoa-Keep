"""Route của phần bạn bè, gắn vào router của module nên dùng chung cách đổi lỗi thành 404.

Mọi thao tác là form thường gửi POST rồi chuyển về trang bạn bè; `in-place.js` thay tại chỗ.
"""

from typing import Annotated

from fastapi import APIRouter, BackgroundTasks, Form, Request
from fastapi.responses import HTMLResponse, RedirectResponse, Response
from sqlmodel import Session

from stoa_keep.core.auth import CurrentUser, DatabaseSession
from stoa_keep.core.push import send_push
from stoa_keep.core.users import User
from stoa_keep.modules.groups import friends
from stoa_keep.modules.groups.presence import list_presence
from stoa_keep.modules.groups.pushes import friend_accepted_push, friend_request_push
from stoa_keep.modules.groups.templating import templates

router = APIRouter(prefix="/friends")


def _friends_page(
    request: Request, session: Session, user: User, find: str = "", error: str | None = None
) -> HTMLResponse:
    friendships = friends.list_friendships(session, user.id)
    return templates.TemplateResponse(
        request,
        "groups/friends.html",
        {
            "friendships": friendships,
            "find": find,
            "found_people": friends.find_new_friends(session, user.id, find),
            "friend_request_count": len(friendships.received),
            "presence_by_user": list_presence(session, user.id),
            "error": error,
        },
        status_code=400 if error else 200,
    )


@router.get("", response_class=HTMLResponse)
def friends_page(
    request: Request, user: CurrentUser, session: DatabaseSession, find: str = ""
) -> HTMLResponse:
    """Bạn bè, lời mời đang chờ; `?find=lan` tìm người để kết bạn."""
    return _friends_page(request, session, user, find)


@router.post("")
def send_friend_request(
    request: Request,
    user: CurrentUser,
    session: DatabaseSession,
    background: BackgroundTasks,
    user_id: Annotated[int, Form()],
) -> Response:
    try:
        is_accepted = friends.send_friend_request(session, user.id, user_id)
    except friends.FriendRequestNotSentError as error:
        return _friends_page(request, session, user, error=str(error))
    push = friend_accepted_push(user) if is_accepted else friend_request_push(user)
    background.add_task(send_push, [user_id], push)
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/{user_id}/accept")
def accept_friend_request(
    user_id: int, user: CurrentUser, session: DatabaseSession, background: BackgroundTasks
) -> RedirectResponse:
    friends.accept_friend_request(session, user.id, user_id)
    background.add_task(send_push, [user_id], friend_accepted_push(user))
    return RedirectResponse("/groups/friends", status_code=303)


@router.post("/{user_id}/remove")
def remove_friendship(
    user_id: int, user: CurrentUser, session: DatabaseSession
) -> RedirectResponse:
    """Từ chối, rút lời mời hoặc hủy kết bạn."""
    friends.remove_friendship(session, user.id, user_id)
    return RedirectResponse("/groups/friends", status_code=303)

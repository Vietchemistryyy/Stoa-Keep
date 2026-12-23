"""Chống CSRF: trang khác không gửi được form thay cho người đang đăng nhập (#15).

Kiểu "double submit cookie": trình duyệt giữ một token ngẫu nhiên trong cookie, và mọi form gửi kèm
đúng token đó. Trang khác khiến trình duyệt gửi được cookie, nhưng không đọc được token để đặt vào
form. Token gắn với trình duyệt chứ không gắn với phiên đăng nhập, nên form đăng nhập cũng được bảo
vệ, và đăng nhập ở tab này không làm hỏng form đang mở ở tab khác.
"""

import secrets

from fastapi import HTTPException, Request
from starlette.datastructures import MutableHeaders
from starlette.requests import HTTPConnection
from starlette.types import ASGIApp, Message, Receive, Scope, Send


def csrf_cookie_name(is_secure: bool) -> str:
    """Tiền tố `__Host-` cấm tên miền con ghi đè cookie, nhưng trình duyệt chỉ nhận qua HTTPS."""
    return "__Host-stoa_csrf" if is_secure else "stoa_csrf"


class CsrfCookieMiddleware:
    """Đặt token vào `request.state.csrf_token` cho template, và tạo cookie khi chưa có."""

    def __init__(self, app: ASGIApp, is_secure: bool) -> None:
        self.app = app
        self.is_secure = is_secure

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return
        cookie_name = csrf_cookie_name(self.is_secure)
        cookie_token = HTTPConnection(scope).cookies.get(cookie_name)
        token = cookie_token or secrets.token_urlsafe(32)
        state = scope.setdefault("state", {})
        state["csrf_token"] = token
        state["csrf_cookie_token"] = cookie_token

        async def send_with_cookie(message: Message) -> None:
            if message["type"] == "http.response.start" and not cookie_token:
                headers = MutableHeaders(scope=message)
                # Chỉ trang HTML mới có form; file tĩnh thì không cần cookie
                if headers.get("content-type", "").startswith("text/html"):
                    # Giữ một năm: form trên điện thoại có thể mở lại sau khi trình duyệt đã tắt
                    cookie = f"{cookie_name}={token}; Max-Age=31536000; Path=/; HttpOnly"
                    secure = "; Secure" if self.is_secure else ""
                    headers.append("Set-Cookie", f"{cookie}; SameSite=Lax{secure}")
            await send(message)

        await self.app(scope, receive, send_with_cookie)


async def require_csrf_token(request: Request) -> None:
    """Dependency của mọi route. Form gửi token trong ô `csrf_token`, JavaScript gửi qua header."""
    if request.method in {"GET", "HEAD", "OPTIONS"}:
        return
    sent_token = request.headers.get("X-CSRF-Token") or (await request.form()).get("csrf_token")
    expected_token = request.state.csrf_cookie_token
    if (
        not expected_token
        or not isinstance(sent_token, str)
        or not secrets.compare_digest(sent_token.encode(), expected_token.encode())
    ):
        raise HTTPException(
            status_code=403, detail="Trang này đã mở quá lâu. Hãy tải lại trang rồi thử lại."
        )

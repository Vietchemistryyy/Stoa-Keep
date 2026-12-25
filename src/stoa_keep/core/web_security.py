"""Chặn các kiểu tấn công web phổ biến cho mọi trang, để từng tính năng không phải tự lo (#15).

Thứ tự một request đi qua: gắn security header, kiểm tra host, chuyển sang HTTPS, chuẩn bị token
CSRF, giới hạn dung lượng gửi lên, rồi mới tới route.
"""

from typing import Any

from fastapi import Depends, FastAPI, HTTPException
from starlette.datastructures import MutableHeaders
from starlette.middleware.httpsredirect import HTTPSRedirectMiddleware
from starlette.middleware.trustedhost import TrustedHostMiddleware
from starlette.types import ASGIApp, Message, Receive, Scope, Send

from stoa_keep.core.config import Settings
from stoa_keep.core.csrf import CsrfCookieMiddleware, require_csrf_token

# Chỉ chạy script và nạp CSS từ chính app. Thuộc tính style="..." trong HTML được phép vì template
# dùng nó để truyền màu danh mục, vị trí điểm trên biểu đồ; nó không chạy được mã.
CONTENT_SECURITY_POLICY = "; ".join(
    [
        "default-src 'self'",
        "script-src 'self'",
        "style-src 'self'",
        "style-src-attr 'unsafe-inline'",
        "img-src 'self' data:",
        "object-src 'none'",
        "base-uri 'none'",
        "form-action 'self'",
        "frame-ancestors 'none'",
    ]
)


def _is_health_check(scope: Scope) -> bool:
    """Docker và nơi host gọi thẳng `/health` bằng HTTP và IP nội bộ, không qua tên miền."""
    return bool(scope["type"] == "http" and scope["path"] == "/health")


class PublicHostMiddleware(TrustedHostMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if _is_health_check(scope):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)


class PublicHttpsMiddleware(HTTPSRedirectMiddleware):
    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if _is_health_check(scope):
            await self.app(scope, receive, send)
        else:
            await super().__call__(scope, receive, send)


class BodySizeLimitMiddleware:
    """Ngừng đọc khi nội dung gửi lên vượt 10 MB, để không ai làm đầy ổ đĩa hay bộ nhớ.

    Đếm lúc đọc thay vì tin `Content-Length`, vì người gửi có thể không khai. Phải chặn ở đây: token
    CSRF nằm trong form, nên cả form được đọc trước khi biết người gửi là ai.
    """

    def __init__(self, app: ASGIApp) -> None:
        self.app = app

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        received_bytes = 0

        async def receive_with_limit() -> Message:
            nonlocal received_bytes
            message = await receive()
            received_bytes += len(message.get("body", b""))
            if received_bytes > 10 * 1024 * 1024:
                raise HTTPException(
                    status_code=413, detail="Nội dung gửi lên quá lớn, tối đa 10 MB."
                )
            return message

        await self.app(scope, receive_with_limit if scope["type"] == "http" else receive, send)


class SecurityHeadersMiddleware:
    def __init__(self, app: ASGIApp, uses_https: bool, docs_path: str | None) -> None:
        self.app = app
        self.uses_https = uses_https
        self.docs_path = docs_path

    async def __call__(self, scope: Scope, receive: Receive, send: Send) -> None:
        if scope["type"] != "http":
            await self.app(scope, receive, send)
            return

        async def send_with_headers(message: Message) -> None:
            if message["type"] == "http.response.start":
                headers = MutableHeaders(scope=message)
                headers["X-Content-Type-Options"] = "nosniff"
                headers["Referrer-Policy"] = "same-origin"
                headers["X-Frame-Options"] = "DENY"
                # App không dùng các quyền này, nên script lạ lọt vào trang cũng không xin được
                headers["Permissions-Policy"] = (
                    "camera=(), microphone=(), geolocation=(), payment=(), usb=()"
                )
                # Trang /docs của FastAPI nạp script từ CDN; trang này chỉ có ở máy local
                if scope["path"] != self.docs_path:
                    headers["Content-Security-Policy"] = CONTENT_SECURITY_POLICY
                if self.uses_https:
                    headers["Strict-Transport-Security"] = "max-age=31536000"
            await send(message)

        await self.app(scope, receive, send_with_headers)


class SecuredApp(FastAPI):
    """FastAPI kèm các lớp bảo vệ ở trên; mọi route đều kiểm tra token CSRF."""

    def __init__(self, settings: Settings, **options: Any) -> None:
        super().__init__(dependencies=[Depends(require_csrf_token)], **options)
        self.uses_https = not settings.is_local
        # Lớp thêm sau nằm ngoài, chạy trước
        self.add_middleware(BodySizeLimitMiddleware)
        self.add_middleware(CsrfCookieMiddleware, is_secure=self.uses_https)
        if self.uses_https:
            self.add_middleware(PublicHttpsMiddleware)
        self.add_middleware(PublicHostMiddleware, allowed_hosts=settings.allowed_hosts)

    def build_middleware_stack(self) -> ASGIApp:
        """Bọc ngoài cả lớp xử lý lỗi 500 của Starlette, để trang lỗi 500 cũng có security header.

        Lớp thêm bằng `add_middleware` luôn nằm bên trong lớp đó.
        """
        return SecurityHeadersMiddleware(
            super().build_middleware_stack(), self.uses_https, self.docs_url
        )

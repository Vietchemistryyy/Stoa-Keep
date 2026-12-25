"""Tải một trang công khai mà địa chỉ do người dùng đưa (ADR-0037).

Người dùng có thể đưa địa chỉ của chính máy chủ hay mạng nội bộ để đọc thứ họ không được xem (SSRF).
Vì vậy app tự tìm IP, chỉ nối tới IP công khai vừa kiểm tra, và kiểm tra lại ở mỗi lần chuyển hướng.
"""

import socket
import time
from dataclasses import dataclass
from email.message import Message
from ipaddress import ip_address

import httpx2


class PublicWebError(Exception):
    """Không tải được trang. Thông báo không chứa địa chỉ, vì địa chỉ là nội dung riêng tư."""


@dataclass(frozen=True)
class PublicPage:
    url: str  # địa chỉ cuối cùng, sau khi chuyển hướng
    is_ok: bool
    media_type: str
    charset: str
    content: bytes
    is_complete: bool  # False khi trang dài hơn mức cho phép và đã bị cắt


def _public_ip(host: str) -> str:
    """Chỉ dùng IPv4: IPv6 có nhiều dạng bọc một địa chỉ IPv4 nội bộ ở bên trong."""
    try:
        found = socket.getaddrinfo(host, None, socket.AF_INET, socket.SOCK_STREAM)
    except (OSError, UnicodeError) as error:
        raise PublicWebError("Không tìm thấy máy chủ của trang") from error
    addresses = [ip_address(address[0]) for *_, address in found]
    if not addresses or any(not ip.is_global or ip.is_multicast for ip in addresses):
        raise PublicWebError("Địa chỉ không phải trang công khai")
    return str(addresses[0])


def _request(url: httpx2.URL) -> httpx2.Request:
    """Nối thẳng tới IP đã kiểm tra, để tên miền không kịp đổi sang IP khác sau lúc kiểm tra."""
    if url.scheme not in ("http", "https") or url.port is not None or url.userinfo:
        raise PublicWebError("Địa chỉ không phải trang công khai")
    return httpx2.Request(
        "GET",
        url.copy_with(host=_public_ip(url.raw_host.decode())),
        headers={
            "Host": url.raw_host.decode(),
            "User-Agent": "Mozilla/5.0 (compatible; StoaKeep/1.0; link preview)",
            "Accept-Language": "vi,en;q=0.8",
            # Nội dung nén vài KB có thể bung ra hàng GB, nên không nhận nội dung nén
            "Accept-Encoding": "identity",
        },
        # Chứng chỉ HTTPS vẫn phải đúng với tên miền, không phải với IP
        extensions={
            "sni_hostname": url.raw_host.decode(),
            "timeout": httpx2.Timeout(5).as_dict(),
        },
    )


def _read(response: httpx2.Response, max_bytes: int, deadline: float) -> tuple[bytes, bool]:
    content = bytearray()
    for chunk in response.iter_bytes():
        content += chunk
        if len(content) > max_bytes:
            return bytes(content[:max_bytes]), False
        if time.monotonic() > deadline:
            raise PublicWebError("Trang trả lời quá chậm")
    return bytes(content), True


def fetch_public_page(
    url: str, max_bytes: int, transport: httpx2.BaseTransport | None = None
) -> PublicPage:
    """Tải tối đa `max_bytes`, theo tối đa 5 lần chuyển hướng, trong khoảng 10 giây.

    Gọi thẳng transport vì `httpx2.Client` ghi mọi địa chỉ vào log.
    """
    deadline = time.monotonic() + 10
    try:
        with transport or httpx2.HTTPTransport(trust_env=False) as connection:
            address = httpx2.URL(url)
            for _ in range(6):
                if time.monotonic() > deadline:
                    raise PublicWebError("Trang trả lời quá chậm")
                response = connection.handle_request(_request(address))
                try:
                    if response.has_redirect_location:
                        address = address.join(response.headers["Location"])
                        continue
                    if response.headers.get("Content-Encoding", "identity") != "identity":
                        raise PublicWebError("Trang trả về nội dung nén")
                    content, is_complete = _read(response, max_bytes, deadline)
                finally:
                    response.close()
                content_type = Message()
                content_type["Content-Type"] = response.headers.get("Content-Type", "")
                return PublicPage(
                    url=str(address),
                    is_ok=response.is_success,
                    media_type=content_type.get_content_type(),
                    charset=content_type.get_content_charset("utf-8"),
                    content=content,
                    is_complete=is_complete,
                )
    except (httpx2.HTTPError, httpx2.InvalidURL) as error:
        raise PublicWebError(f"Không tải được trang: {type(error).__name__}") from error
    raise PublicWebError("Trang chuyển hướng quá nhiều lần")

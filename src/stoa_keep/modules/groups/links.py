"""Tìm địa chỉ web trong tin nhắn. Tin vẫn lưu là chữ thường, link được nhận ra mỗi lần đọc."""

import re
from dataclasses import dataclass
from urllib.parse import urlsplit


@dataclass(frozen=True)
class Link:
    """Một địa chỉ trong tin; `text` là đúng chữ người gửi viết, `url` là nơi mở tới."""

    text: str
    url: str


def _without_trailing_punctuation(text: str) -> str:
    """Bỏ dấu câu đứng sau link. Dấu đóng ngoặc chỉ bỏ khi không có dấu mở ở trong link."""
    while text:
        opening = {")": "(", "]": "[", "}": "{"}.get(text[-1])
        is_unmatched = opening is not None and text.count(text[-1]) > text.count(opening)
        if not is_unmatched and text[-1] not in ".,;:!?'…*":
            break
        text = text[:-1]
    return text


def _link(text: str) -> Link | None:
    url = text if "://" in text else f"https://{text}"
    try:
        address = urlsplit(url)
    except ValueError:
        return None
    # "https://google.com@trang-khac.com" mở trang-khac.com nhưng nhìn như Google
    if not address.hostname or "." not in address.hostname or address.username is not None:
        return None
    return Link(text, url)


def split_links(body: str) -> list[str | Link]:
    """Tách "xem https://a.vn nhé" thành link và chữ thường."""
    parts: list[str | Link] = []
    position = 0
    pattern = r"(?<![\w@./])(?:https?://|www\.)[^\s<>\"“”]+"
    for match in re.finditer(pattern, body, flags=re.IGNORECASE):
        link = _link(_without_trailing_punctuation(match[0]))
        if link is None:
            continue
        if match.start() > position:
            parts.append(body[position : match.start()])
        parts.append(link)
        position = match.start() + len(link.text)
    if position < len(body):
        parts.append(body[position:])
    return parts


def first_link(body: str) -> Link | None:
    return next((part for part in split_links(body) if isinstance(part, Link)), None)


def without_links(body: str) -> str:
    return " ".join(part for part in split_links(body) if isinstance(part, str))

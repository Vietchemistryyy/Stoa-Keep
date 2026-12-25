"""Đọc ảnh, tiêu đề của trang mà một link trỏ tới (ADR-0037).

TikTok và YouTube có oEmbed, là cách chính thức để trang khác lấy thông tin bài đăng. Các trang còn
lại dùng thẻ Open Graph trong HTML, thứ mà mọi mạng xã hội đều đọc.
"""

import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from pydantic import BaseModel, ValidationError

from stoa_keep.core.pictures import InvalidPictureError
from stoa_keep.core.public_web import PublicPage, PublicWebError, fetch_public_page
from stoa_keep.modules.groups.images import PreparedImage, prepare_link_image


@dataclass(frozen=True)
class PagePreview:
    site_name: str
    title: str
    description: str
    is_video: bool
    image: PreparedImage | None


class _OEmbed(BaseModel):
    """Phần dùng tới trong câu trả lời oEmbed (https://oembed.com)."""

    title: str = ""
    author_name: str = ""
    provider_name: str = ""
    thumbnail_url: str = ""


class _HeadReader(HTMLParser):
    """Gom thẻ meta và title; thẻ xuất hiện trước được giữ."""

    def __init__(self) -> None:
        super().__init__()
        self.values: dict[str, str] = {}
        self._is_in_title = False

    def handle_starttag(self, tag: str, attrs: list[tuple[str, str | None]]) -> None:
        self._is_in_title = tag == "title"
        if tag == "meta":
            attributes = dict(attrs)
            name = attributes.get("property") or attributes.get("name") or ""
            if content := (attributes.get("content") or "").strip():
                self.values.setdefault(name.lower(), content)

    def handle_endtag(self, tag: str) -> None:
        self._is_in_title = False

    def handle_data(self, data: str) -> None:
        if self._is_in_title:
            self.values.setdefault("title", data)


def _clean(text: str, max_length: int) -> str:
    text = " ".join(text.replace("\0", "").split())
    return text if len(text) <= max_length else f"{text[: max_length - 1]}…"


def _image(url: str) -> PreparedImage | None:
    """None khi trang không có ảnh dùng được; thẻ vẫn hiện, chỉ thiếu ảnh."""
    if not url:
        return None
    try:
        page = fetch_public_page(url, max_bytes=3 * 1024 * 1024)
        if not page.is_ok or not page.is_complete:
            return None
        image = prepare_link_image(page.content)
    except (PublicWebError, InvalidPictureError):
        return None
    # Nhỏ hơn mức này là logo hay ảnh đếm lượt xem, phóng lên sẽ vỡ
    return image if min(image.width, image.height) >= 100 else None


def _oembed_address(url: str) -> str | None:
    """Nơi hỏi thông tin của một bài đăng; None khi trang này không có oEmbed mà app biết."""
    address = urlsplit(url)
    host = (address.hostname or "").removeprefix("www.").removeprefix("m.")
    if host == "tiktok.com" and (
        post := re.match(r"/(@[^/]+)/(?:video|photo)/(\d+)", address.path)
    ):
        # oEmbed của TikTok chỉ nhận dạng /video/, kể cả với bài ảnh
        post_url = f"https://www.tiktok.com/{post[1]}/video/{post[2]}"
        return f"https://www.tiktok.com/oembed?url={quote(post_url, safe='')}"
    if host == "youtu.be" or (
        host == "youtube.com" and re.match(r"/(watch|shorts/|live/|playlist)", address.path)
    ):
        return f"https://www.youtube.com/oembed?format=json&url={quote(url, safe='')}"
    return None


def _oembed_preview(url: str) -> PagePreview | None:
    oembed_address = _oembed_address(url)
    if oembed_address is None:
        return None
    try:
        page = fetch_public_page(oembed_address, max_bytes=100 * 1024)
        post = _OEmbed.model_validate_json(page.content)
    except (PublicWebError, ValidationError):
        return None
    if not page.is_ok or not (post.title or post.thumbnail_url):
        return None
    return PagePreview(
        site_name=_clean(post.provider_name, 80),
        title=_clean(post.title or post.author_name, 200),
        description=_clean(post.author_name if post.title else "", 200),
        is_video="/photo/" not in url,
        image=_image(post.thumbnail_url),
    )


def _open_graph_preview(page: PublicPage) -> PagePreview | None:
    # Trang bắt đăng nhập thì chỉ có tiêu đề của trang đăng nhập, không nói gì về bài được gửi
    if not page.is_ok or page.media_type != "text/html" or "/login" in urlsplit(page.url).path:
        return None
    head = re.split(rb"</head\s*>", page.content, maxsplit=1, flags=re.IGNORECASE)[0]
    reader = _HeadReader()
    try:
        reader.feed(head.decode(page.charset, errors="replace"))
    except LookupError:  # trang khai một bảng mã không có thật
        reader.feed(head.decode(errors="replace"))
    values = reader.values
    title = values.get("og:title") or values.get("twitter:title") or values.get("title", "")
    if not title.strip():
        return None
    image_url = values.get("og:image") or values.get("og:image:url") or values.get("twitter:image")
    try:
        image = _image(urljoin(page.url, image_url)) if image_url else None
    except ValueError:  # địa chỉ ảnh viết sai
        image = None
    host = urlsplit(page.url).hostname or ""
    return PagePreview(
        site_name=_clean(values.get("og:site_name") or host.removeprefix("www."), 80),
        title=_clean(title, 200),
        description=_clean(values.get("og:description") or values.get("description", ""), 200),
        is_video=values.get("og:type", "").startswith("video") or "og:video" in values,
        image=image,
    )


def fetch_page_preview(url: str) -> PagePreview | None:
    """None khi không lấy được gì để hiện. Link rút gọn như vt.tiktok.com được mở ra trước."""
    if preview := _oembed_preview(url):
        return preview
    try:
        page = fetch_public_page(url, max_bytes=512 * 1024)
    except PublicWebError:
        return None
    if page.url != url and (preview := _oembed_preview(page.url)):
        return preview
    return _open_graph_preview(page)

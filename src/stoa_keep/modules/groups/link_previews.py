"""Đọc ảnh, tiêu đề của trang mà một link trỏ tới (ADR-0037).

YouTube có oEmbed, là cách chính thức để trang khác lấy thông tin video. TikTok thì oEmbed không còn
tiêu đề và ảnh, trang cũng không có Open Graph, nên đọc từ dữ liệu mà trang bài đăng mang theo. Các
trang còn lại dùng thẻ Open Graph trong HTML.
"""

import json
import re
from dataclasses import dataclass
from html.parser import HTMLParser
from urllib.parse import quote, urljoin, urlsplit

from pydantic import BaseModel, Field, ValidationError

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
    thumbnail_url: str = ""


class _TikTokAuthor(BaseModel):
    nickname: str = ""


class _TikTokVideo(BaseModel):
    cover: str = ""


class _TikTokPost(BaseModel):
    """Phần dùng tới của một bài đăng; `image_post` chỉ có ở bài ảnh, khi đó `cover` là ảnh đầu."""

    desc: str = ""
    author: _TikTokAuthor = _TikTokAuthor()
    video: _TikTokVideo = _TikTokVideo()
    image_post: dict[str, object] | None = Field(default=None, alias="imagePost")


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


def _host(url: str) -> str:
    return (urlsplit(url).hostname or "").removeprefix("www.").removeprefix("m.")


def _youtube_preview(url: str) -> PagePreview | None:
    try:
        page = fetch_public_page(
            f"https://www.youtube.com/oembed?format=json&url={quote(url, safe='')}",
            max_bytes=100 * 1024,
        )
        video = _OEmbed.model_validate_json(page.content)
    except (PublicWebError, ValidationError):
        return None
    if not page.is_ok or not video.title:
        return None
    return PagePreview(
        site_name="YouTube",
        title=_clean(video.title, 200),
        description=_clean(video.author_name, 200),
        is_video=True,
        image=_image(video.thumbnail_url),
    )


def _tiktok_post(content: str) -> _TikTokPost | None:
    """None khi trang không mang theo bài đăng, ví dụ bài đã xóa hoặc TikTok đổi cách làm trang."""
    data = re.search(
        r'<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__"[^>]*>(.*?)</script>', content, re.DOTALL
    )
    if data is None:
        return None
    try:
        post = json.loads(data[1])["__DEFAULT_SCOPE__"]["webapp.video-detail"]["itemInfo"]
        return _TikTokPost.model_validate(post["itemStruct"])
    except (ValueError, KeyError, TypeError):  # ValidationError là một loại ValueError
        return None


def _tiktok_preview(author: str, post_id: str) -> PagePreview | None:
    """Mở bài theo dạng /video/ kể cả với bài ảnh, vì trang /photo/ không mang theo bài đăng."""
    try:
        page = fetch_public_page(
            f"https://www.tiktok.com/{author}/video/{post_id}", max_bytes=1024 * 1024
        )
    except PublicWebError:
        return None
    post = _tiktok_post(page.content.decode(errors="replace"))
    if post is None or not (post.desc or post.author.nickname):
        return None
    return PagePreview(
        site_name="TikTok",
        title=_clean(post.desc or post.author.nickname, 200),
        description=_clean(post.author.nickname if post.desc else "", 200),
        is_video=post.image_post is None,
        image=_image(post.video.cover),
    )


def _known_site_preview(url: str) -> PagePreview | None:
    """None khi đây không phải bài đăng của trang mà app có cách đọc riêng, hoặc không đọc được."""
    host, path = _host(url), urlsplit(url).path
    if host == "tiktok.com" and (post := re.match(r"/(@[^/]*)/(?:video|photo)/(\d+)", path)):
        return _tiktok_preview(post[1], post[2])
    if host == "youtu.be" or (
        host == "youtube.com" and re.match(r"/(watch|shorts/|live/|playlist)", path)
    ):
        return _youtube_preview(url)
    return None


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
    # Tiêu đề chung của TikTok khi không đọc được bài: có thẻ cũng không nói được gì
    if not title.strip() or title == "TikTok - Make Your Day":
        return None
    image_url = values.get("og:image") or values.get("og:image:url") or values.get("twitter:image")
    try:
        image = _image(urljoin(page.url, image_url)) if image_url else None
    except ValueError:  # địa chỉ ảnh viết sai
        image = None
    return PagePreview(
        site_name=_clean(values.get("og:site_name") or _host(page.url), 80),
        title=_clean(title, 200),
        description=_clean(values.get("og:description") or values.get("description", ""), 200),
        is_video=values.get("og:type", "").startswith("video") or "og:video" in values,
        image=image,
    )


def fetch_page_preview(url: str) -> PagePreview | None:
    """None khi không lấy được gì để hiện. Link rút gọn như vt.tiktok.com được mở ra trước."""
    if preview := _known_site_preview(url):
        return preview
    try:
        page = fetch_public_page(url, max_bytes=512 * 1024)
    except PublicWebError:
        return None
    if page.url != url and (preview := _known_site_preview(page.url)):
        return preview
    return _open_graph_preview(page)

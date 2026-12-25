"""Link trong tin bấm được và có thẻ xem trước (ADR-0037)."""

import json
from io import BytesIO

import pytest
from cryptography.fernet import Fernet
from PIL import Image
from sqlmodel import select, text

from stoa_keep.core.config import get_settings
from stoa_keep.core.public_web import PublicPage, PublicWebError
from stoa_keep.modules.groups import link_preview_jobs, link_previews, router, service
from stoa_keep.modules.groups.images import prepare_link_image
from stoa_keep.modules.groups.link_previews import PagePreview, fetch_page_preview
from stoa_keep.modules.groups.links import Link, split_links
from stoa_keep.modules.groups.models import GroupLinkPreview, GroupMessageMention
from stoa_keep.modules.groups.stored_messages import encrypt_stored_messages


def picture_file(size=(900, 1600)) -> bytes:
    file = BytesIO()
    Image.new("RGB", size, "teal").save(file, "JPEG")
    return file.getvalue()


# ---------- Nhận ra link ----------


@pytest.mark.parametrize(
    ("body", "link"),
    [
        ("https://a.vn/x?b=1&c=2#d", "https://a.vn/x?b=1&c=2#d"),
        ("xem https://a.vn/x, hay lắm", "https://a.vn/x"),
        ("(ở https://a.vn/x)", "https://a.vn/x"),
        (
            "https://vi.wikipedia.org/wiki/Zeno_(Kition).",
            "https://vi.wikipedia.org/wiki/Zeno_(Kition)",
        ),
        ("HTTPS://A.VN", "HTTPS://A.VN"),
        (
            "https://www.tiktok.com/@_a2/photo/76?_r=1&_t=ZS-9",
            "https://www.tiktok.com/@_a2/photo/76?_r=1&_t=ZS-9",
        ),
    ],
)
def test_finds_link_without_the_punctuation_after_it(body, link):
    assert [part for part in split_links(body) if isinstance(part, Link)] == [Link(link, link)]
    assert (
        "".join(part if isinstance(part, str) else part.text for part in split_links(body)) == body
    )


def test_address_starting_with_www_opens_over_https():
    assert split_links("www.a.vn nhé") == [Link("www.a.vn", "https://www.a.vn"), " nhé"]


@pytest.mark.parametrize(
    "body",
    [
        "javascript:alert(1)",
        "https://",
        "http://localhost/x",
        "https://google.com@lua-dao.vn",
        "https://[hong",
        "lan@www.a.vn",
        "phở 1.000.000đ...",
    ],
)
def test_other_text_is_not_a_link(body):
    assert split_links(body) == [body]


# ---------- Đọc trang ----------


@pytest.fixture
def web(monkeypatch) -> dict[str, PublicPage]:
    """Các trang có trên mạng trong test, theo địa chỉ; trang khác thì không tải được."""
    pages: dict[str, PublicPage] = {}

    def fetch(url, max_bytes):
        if url not in pages:
            raise PublicWebError("Không tải được trang")
        return pages[url]

    monkeypatch.setattr(link_previews, "fetch_public_page", fetch)
    return pages


def page(url, content, media_type="text/html", **options) -> PublicPage:
    content = content if isinstance(content, bytes) else content.encode()
    values = {"is_ok": True, "charset": "utf-8", "is_complete": True, **options}
    return PublicPage(url=url, media_type=media_type, content=content, **values)


def tiktok_page(post: dict[str, object]) -> str:
    """Trang bài đăng như TikTok trả về: tiêu đề chung, còn bài nằm trong JSON."""
    scope = {"webapp.video-detail": {"itemInfo": {"itemStruct": post}}}
    return (
        "<title>TikTok - Make Your Day</title><body>"
        '<script id="__UNIVERSAL_DATA_FOR_REHYDRATION__" type="application/json">'
        f"{json.dumps({'__DEFAULT_SCOPE__': scope})}</script>"
    )


@pytest.mark.parametrize("is_photo", [False, True], ids=["video", "bài ảnh"])
@pytest.mark.parametrize(
    "url",
    [
        "https://www.tiktok.com/@_a2/video/76?_r=1",
        "https://www.tiktok.com/@_a2/photo/76?_r=1&image_index=1",
        "https://vt.tiktok.com/ZS9/",
    ],
    ids=["dạng video", "dạng photo", "link rút gọn"],
)
def test_tiktok_post_is_read_from_its_page(web, url, is_photo):
    address = "https://www.tiktok.com/@_a2/video/76"
    web["https://vt.tiktok.com/ZS9/"] = page("https://www.tiktok.com/@_a2/photo/76?_t=1", "")
    post = {
        "desc": "Hoàng hôn\n #bien",
        "author": {"nickname": "Mai", "id": "1"},
        "video": {"cover": "https://anh.vn/1.jpg", "duration": 10},
        **({"imagePost": {"images": []}} if is_photo else {}),
    }
    web[address] = page(address, tiktok_page(post))
    web["https://anh.vn/1.jpg"] = page("https://anh.vn/1.jpg", picture_file(), "image/jpeg")
    preview = fetch_page_preview(url)
    assert (preview.site_name, preview.title, preview.description, preview.is_video) == (
        "TikTok",
        "Hoàng hôn #bien",
        "Mai",
        not is_photo,
    )
    assert (preview.image.content_type, preview.image.width, preview.image.height) == (
        "image/webp",
        360,
        640,
    )


@pytest.mark.parametrize(
    "content",
    [
        "<title>TikTok - Make Your Day</title>",
        tiktok_page({"desc": 5}),
        tiktok_page({}),
        tiktok_page({}).replace("webapp.video-detail", "webapp.ten-moi"),
        tiktok_page({}).replace("}</script>", "</script>"),
    ],
    ids=["không có dữ liệu", "sai kiểu", "rỗng", "đổi tên mục", "JSON hỏng"],
)
def test_unreadable_tiktok_page_has_no_card(web, content):
    url = "https://www.tiktok.com/@_a2/video/76"
    web[url] = page(url, content)
    assert fetch_page_preview(url) is None


def test_youtube_video_uses_oembed(web):
    address = "https://www.youtube.com/oembed?format=json&url=https%3A%2F%2Fyoutu.be%2Fabc"
    web[address] = page(address, '{"title": "Bài giảng", "author_name": "Mai", "width": 200}')
    preview = fetch_page_preview("https://youtu.be/abc")
    assert (preview.site_name, preview.title, preview.is_video) == ("YouTube", "Bài giảng", True)


def test_page_falls_back_to_open_graph_when_oembed_fails(web):
    url = "https://www.youtube.com/watch?v=abc"
    web[url] = page(url, '<meta property="og:title" content="Video của Mai">')
    assert fetch_page_preview(url).title == "Video của Mai"


def test_other_page_uses_open_graph(web):
    url = "https://bao.vn/bai-1"
    web[url] = page(
        url,
        """<html><head><title>Tên trang</title>
        <meta property="og:title" content="Tin &quot;nóng&quot; &amp; mới">
        <meta name="description" content="Tóm tắt"><meta property="og:type" content="video.other">
        <meta property="og:image" content="/anh.jpg"></head>
        <body><meta property="og:description" content="ngoài phần head"></body>""",
    )
    web["https://bao.vn/anh.jpg"] = page("https://bao.vn/anh.jpg", picture_file((800, 400)))
    preview = fetch_page_preview(url)
    assert (preview.site_name, preview.title, preview.description, preview.is_video) == (
        "bao.vn",
        'Tin "nóng" & mới',
        "Tóm tắt",
        True,
    )
    assert (preview.image.width, preview.image.height) == (640, 320)


@pytest.mark.parametrize(
    "image",
    [picture_file((1, 1)), b"<svg/>", None],
    ids=["ảnh đếm lượt xem", "không phải ảnh", "không tải được"],
)
def test_card_without_usable_image_still_has_a_title(web, image):
    url = "https://bao.vn/"
    web[url] = page(url, '<title>Báo</title><meta property="og:image" content="/anh">')
    if image:
        web["https://bao.vn/anh"] = page("https://bao.vn/anh", image)
    preview = fetch_page_preview(url)
    assert (preview.title, preview.image) == ("Báo", None)


@pytest.mark.parametrize(
    "answer",
    [
        page("https://a.vn/x", "<title>Không có trang này</title>", is_ok=False),
        page("https://a.vn/accounts/login/?next=x", "<title>Đăng nhập</title>"),
        page("https://a.vn/x", "<title> </title>"),
        page("https://a.vn/x", b"%PDF-1.7 <title>x</title>", "application/pdf"),
    ],
    ids=["lỗi", "bắt đăng nhập", "không có tiêu đề", "không phải HTML"],
)
def test_page_that_says_nothing_has_no_card(web, answer):
    assert fetch_page_preview("https://a.vn/x") is None
    web["https://a.vn/x"] = answer
    assert fetch_page_preview("https://a.vn/x") is None


def test_unknown_charset_does_not_break_the_card(web):
    web["https://a.vn/"] = page("https://a.vn/", "<title>Chào</title>", charset="la-lung")
    assert fetch_page_preview("https://a.vn/").title == "Chào"


# ---------- Trong cuộc trò chuyện ----------


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def group_id(db_session, user) -> int:
    return service.create_group(db_session, user.id, "Nhà mình").id


@pytest.fixture
def preview() -> PagePreview:
    return PagePreview("TikTok", "Hoàng hôn <3", "Mai", True, prepare_link_image(picture_file()))


@pytest.fixture
def linked_message(db_session, user, group_id, preview):
    """Một tin có link đã có thẻ xem trước."""
    message = service.send_message(db_session, user.id, group_id, "Xem https://bi-mat.vn/v nhé")
    service.save_link_preview(
        db_session, user.id, group_id, message.id, "https://bi-mat.vn/v", preview
    )
    return message


def test_link_in_a_name_like_address_mentions_nobody(db_session, make_user, user, group_id):
    lan = make_user("lan@example.com")
    service.add_members(db_session, user.id, group_id, [lan.id], None)
    service.send_message(db_session, user.id, group_id, "https://tiktok.com/@lan/video/1")
    assert db_session.exec(select(GroupMessageMention)).all() == []
    service.send_message(db_session, user.id, group_id, "@lan https://tiktok.com/@lan/video/1")
    [message] = service.read_latest_messages(db_session, user.id, group_id, 1000).messages[-1:]
    assert message.body_parts[-1] == Link(*["https://tiktok.com/@lan/video/1"] * 2)
    assert message.body_parts[0].text == "@lan"


def test_card_reaches_open_pages_without_becoming_a_new_message(
    db_session, user, group_id, preview
):
    message = service.send_message(db_session, user.id, group_id, "https://a.vn/v")
    seen = service.list_changes(db_session, user.id, group_id, 0).revision
    service.save_link_preview(db_session, user.id, group_id, message.id, "https://a.vn/v", preview)
    changes = service.list_changes(db_session, user.id, group_id, seen)
    assert changes.new_messages == []
    [changed] = changes.changed_messages
    assert (changed.link_preview.title, changed.link_preview.url) == (
        "Hoàng hôn <3",
        "https://a.vn/v",
    )


def test_card_is_encrypted_and_hidden_without_the_key(
    db_session, user, group_id, linked_message, monkeypatch
):
    [row] = db_session.connection().execute(text("SELECT * FROM group_link_preview")).mappings()
    for column in ("url", "site_name", "title", "description"):
        assert row[column].startswith("encrypted:v1:")
    assert bytes(row["image"]).startswith(b"encrypted:v1:")

    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", Fernet.generate_key().decode())
    get_settings.cache_clear()
    db_session.expire_all()
    [message] = service.read_latest_messages(db_session, user.id, group_id, 1000).messages[-1:]
    assert message.link_preview is None


def test_card_saved_before_the_key_gets_encrypted(db_session, user, group_id, preview, monkeypatch):
    key = get_settings().message_encryption_key.get_secret_value()
    message = service.send_message(db_session, user.id, group_id, "https://a.vn/v")
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", "")
    get_settings.cache_clear()
    service.save_link_preview(db_session, user.id, group_id, message.id, "https://a.vn/v", preview)
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", key)
    get_settings.cache_clear()

    assert encrypt_stored_messages(db_session) == 1
    assert encrypt_stored_messages(db_session) == 0
    assert db_session.scalar(text("SELECT title FROM group_link_preview")).startswith("encrypted")
    assert service.get_link_image(db_session, user.id, group_id, message.id)[8:12] == b"WEBP"


def test_deleting_the_message_deletes_the_card(db_session, user, group_id, linked_message):
    service.delete_message(db_session, user.id, group_id, linked_message.id)
    assert db_session.exec(select(GroupLinkPreview)).all() == []


def test_card_keeps_its_text_when_image_storage_is_full(
    db_session, user, group_id, linked_message, preview
):
    row = db_session.exec(select(GroupLinkPreview)).one()
    row.byte_size = 30 * 1024 * 1024
    db_session.add(row)
    message = service.send_message(db_session, user.id, group_id, "https://a.vn/v")
    service.save_link_preview(db_session, user.id, group_id, message.id, "https://a.vn/v", preview)
    [shown] = service.read_latest_messages(db_session, user.id, group_id, 1000).messages[-1:]
    assert (shown.link_preview.title, shown.link_preview.image_width) == ("Hoàng hôn <3", 0)
    with pytest.raises(service.MessageNotFoundError):
        service.get_link_image(db_session, user.id, group_id, message.id)


def test_job_adds_the_card_unless_the_message_is_gone(
    db_session, user, group_id, preview, monkeypatch
):
    monkeypatch.setattr(link_preview_jobs, "fetch_page_preview", lambda url: preview)
    kept = service.send_message(db_session, user.id, group_id, "https://a.vn/1")
    deleted = service.send_message(db_session, user.id, group_id, "https://a.vn/2")
    kept_id, deleted_id = kept.id, deleted.id
    service.delete_message(db_session, user.id, group_id, deleted_id)
    for message_id in (kept_id, deleted_id):
        link_preview_jobs.add_link_preview(user.id, group_id, message_id, "https://a.vn/1")
    assert db_session.exec(select(GroupLinkPreview.message_id)).all() == [kept_id]


def test_sending_a_link_returns_a_link_and_queues_its_card(
    logged_in_client, db_session, monkeypatch
):
    queued = []
    monkeypatch.setattr(router, "queue_link_preview", lambda message: queued.append(message.body))
    group_id = service.create_group(db_session, logged_in_client.user.id, "Nhà").id
    response = logged_in_client.post(
        f"/groups/{group_id}/partials/changes",
        data={"message": 'https://a.vn/?x=1&y="><script>', "after": 0},
    )
    assert (
        '<a href="https://a.vn/?x=1&amp;y=" target="_blank" rel="noopener noreferrer nofollow">'
        in response.text
    )
    assert "<script>" not in response.text
    logged_in_client.post(f"/groups/{group_id}/messages", data={"message": "https://b.vn"})
    assert queued == ['https://a.vn/?x=1&y="><script>', "https://b.vn"]


def test_page_shows_the_card_and_serves_its_image(
    client, user, password, log_in, group_id, linked_message
):
    log_in(client, user.email, password)
    shown = client.get(f"/groups/{group_id}").text
    assert 'class="link-preview" href="https://bi-mat.vn/v" target="_blank"' in shown
    assert "Hoàng hôn &lt;3" in shown
    assert "Video trên TikTok" in shown
    image = client.get(f"/groups/{group_id}/messages/{linked_message.id}/link-image")
    assert (image.status_code, image.headers["Content-Type"]) == (200, "image/webp")
    changes = client.get(f"/groups/{group_id}/partials/changes?after=2").text
    assert (
        f'<div id="link-preview-{linked_message.id}" class="link-preview-slot" hx-swap-oob="true">'
        in changes
    )


def test_link_is_plain_text_inside_quotes_and_pinned_messages(
    client, db_session, user, password, log_in, group_id, linked_message
):
    service.toggle_pin(db_session, user.id, group_id, linked_message.id)
    service.send_message(db_session, user.id, group_id, "Hay", reply_to_id=linked_message.id)
    log_in(client, user.email, password)
    shown = client.get(f"/groups/{group_id}").text
    assert shown.count("Xem https://bi-mat.vn/v nhé") >= 2
    assert shown.count('<a href="https://bi-mat.vn/v"') == 1


def test_outsider_and_newcomer_cannot_open_the_image(
    db_session, make_user, user, group_id, linked_message
):
    lan = make_user("lan@example.com")
    with pytest.raises(service.GroupNotFoundError):
        service.get_link_image(db_session, lan.id, group_id, linked_message.id)
    service.add_members(db_session, user.id, group_id, [lan.id], 0)
    with pytest.raises(service.MessageNotFoundError):
        service.get_link_image(db_session, lan.id, group_id, linked_message.id)

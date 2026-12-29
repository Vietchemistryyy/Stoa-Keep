import re
from datetime import UTC, datetime, timedelta

import pytest

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.users import grant_admin
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.web.quotes import EVENING_QUOTES, MORNING_QUOTES, OPENING_QUOTES


def links_without_button_shape(html: str) -> list[str]:
    """Các thẻ <a> có chữ mà không mang class nào vẽ thành nút hay thẻ.

    Trình duyệt sẽ gạch chân những thẻ này. Menu và tên ngày trong sổ có kiểu riêng nên bỏ qua.
    """
    html = re.sub(r"<(nav|h2)\b.*?</\1>", "", html, flags=re.DOTALL)
    return [
        link
        for link in re.findall(r"<a\b.*?</a>", html, flags=re.DOTALL)
        if re.sub(r"<[^>]*>", "", link).strip()
        and not re.search(r'class="(button|pill|brand|module-card|menu-item|skip-link)\b', link)
    ]


def test_visitor_sees_opening_page_with_quotes(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 200
    for quote in OPENING_QUOTES:
        assert quote.text in response.text
        assert quote.work in response.text
    assert 'href="/signup"' in response.text
    assert 'href="/login"' in response.text


def test_home_page_after_login(logged_in_client):
    response = logged_in_client.get("/")
    assert response.status_code == 200
    assert "Hôm nay của bạn thế nào?" in response.text
    assert "viet@example.com" in response.text
    # Thẻ chi tiêu do module tự đăng ký
    assert "Tháng này" in response.text
    assert "0 ₫" in response.text


def current_closing_quote(html: str) -> str:
    """Câu đang hiện ở cuối trang chủ; các câu khác có trong trang nhưng đang ẩn."""
    return re.search(r'class="quote is-current">\s*<q[^>]*>(.*?)</q>', html).group(1)


@pytest.mark.parametrize(
    ("utc_hour", "title", "quotes"),
    [(0, "Cho buổi sáng", MORNING_QUOTES), (14, "Cho buổi tối", EVENING_QUOTES)],
)
def test_home_page_shows_quotes_for_the_local_time_of_day(
    logged_in_client, monkeypatch, utc_hour, title, quotes
):
    now = datetime(2026, 12, 24, utc_hour, tzinfo=UTC)
    monkeypatch.setattr("stoa_keep.web.pages.utc_now", lambda: now)
    page = logged_in_client.get("/").text
    assert title in page
    assert current_closing_quote(page) == quotes[0].text
    for quote in quotes:
        assert quote.text in page
    assert "/static/quotes.js" in page


def test_closing_quote_never_asks_to_be_pressed(logged_in_client):
    page = logged_in_client.get("/").text
    closing_quote = page[
        page.index('<div class="closing-quote">') : page.index('<aside id="chat-window"')
    ]
    assert "Nhấn" not in closing_quote
    assert "<a" not in closing_quote
    assert "<button" not in closing_quote


def test_browser_checks_static_files_for_a_new_version(client):
    response = client.get("/static/quotes.js")
    assert response.headers["cache-control"] == "no-cache"
    unchanged = client.get("/static/quotes.js", headers={"If-None-Match": response.headers["etag"]})
    assert unchanged.status_code == 304


def test_pages_load_scripts_only_from_the_app(client):
    scripts = re.findall(r'<script src="([^"]+)"', client.get("/").text)
    assert any(script.endswith("/static/vendor/htmx.min.js") for script in scripts)
    assert scripts[-2].endswith("/static/vendor/alpine-csp.min.js")
    for script in scripts:
        assert script.startswith("http://testserver/static/")
        assert client.get(script).status_code == 200


@pytest.mark.parametrize("path", ["/", "/login", "/signup"])
def test_visitor_pages_have_no_underlined_links(client, path):
    assert links_without_button_shape(client.get(path).text) == []


def test_inner_pages_have_no_underlined_links(logged_in_client, db_session, make_user):
    grant_admin(db_session, logged_in_client.user.email)
    other = make_user("other@example.com")
    category = expenses.create_category(db_session, logged_in_client.user.id, "Thú cưng")
    logged_in_client.post(
        "/expenses",
        data={"line": "50k", "category_id": category.id, "spent_on": "22/12/2026"},
    )
    for path in (
        "/",
        "/expenses?month=2026-12",
        "/expenses/day/2026-12-22",
        "/expenses/categories",
        f"/expenses/categories/{category.id}/delete",
        "/password",
        "/profile",
        "/admin",
        "/admin/scenes",
        f"/admin/accounts/{other.id}/lock",
    ):
        page = logged_in_client.get(path)
        assert page.status_code == 200, path
        assert links_without_button_shape(page.text) == [], path


def test_deleting_an_account_stands_apart_from_other_operations(
    logged_in_client, db_session, make_user
):
    grant_admin(db_session, logged_in_client.user.email)
    other = make_user("other@example.com")
    page = logged_in_client.get("/admin").text
    assert f'href="/admin/accounts/{other.id}/delete" class="pill is-risky"' in page
    assert f'href="/admin/accounts/{other.id}/lock" class="pill"' in page


def test_header_loads_script_that_shows_hidden_menu_items(logged_in_client):
    assert "/static/site-nav.js" in logged_in_client.get("/").text
    assert logged_in_client.get("/static/site-nav.js").status_code == 200


def test_every_delete_question_can_be_dismissed(logged_in_client):
    """`delete-confirm.js` thêm nút "Thôi" cạnh nút gửi, nên khung trang phải nạp nó."""
    assert "delete-confirm.js" in logged_in_client.get("/").text
    # Không có JavaScript thì chỉ đóng được bằng cách bấm lại vào nút đã mở câu hỏi
    styles = logged_in_client.get("/static/evening.css").text
    assert not re.search(r"\.delete-task\[open\] summary \{[^}]*display: none", styles)


@pytest.mark.parametrize("path", ["/", "/login", "/signup"])
def test_visitor_pages_can_report_results(client, path):
    page = client.get(path).text
    assert "data-notice" in page
    assert "data-connection-notice" in page


def test_app_pages_have_one_place_for_notices(logged_in_client):
    page = logged_in_client.get("/expenses").text
    assert page.count(" data-notice>") == 1
    assert page.index("notice.js") < page.index("form-messages.js") < page.index("in-place.js")


@pytest.mark.parametrize(
    ("path", "heading"), [("/privacy", "Quyền riêng tư"), ("/terms", "Điều khoản sử dụng")]
)
def test_visitor_can_read_policies_from_opening_page(client, path, heading):
    assert f'href="{path}"' in client.get("/").text
    response = client.get(path, follow_redirects=False)
    assert response.status_code == 200
    assert f"<h1>{heading}</h1>" in response.text
    assert links_without_button_shape(response.text) == []


def test_privacy_page_claims_encryption_only_when_a_key_is_set(client, monkeypatch):
    page = client.get("/privacy").text
    assert "được mã hóa trước khi lưu" in page
    assert "số tiền, ghi chú và tên danh mục chi tiêu" in page
    monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", "")
    get_settings.cache_clear()
    page = client.get("/privacy").text
    assert "được mã hóa trước khi lưu" not in page
    assert "được mã hóa như tin nhắn" not in page
    assert "vì app không mã hóa đầu cuối." in page


def test_security_contact_is_public_and_not_expired(client):
    response = client.get("/.well-known/security.txt", follow_redirects=False)
    assert response.status_code == 200
    assert response.headers["content-type"] == "text/plain; charset=utf-8"
    fields = dict(line.split(": ", 1) for line in response.text.splitlines())
    assert fields["Contact"].startswith("https://")
    # RFC 9116 khuyên hạn dưới một năm
    assert (
        timedelta(0) < datetime.fromisoformat(fields["Expires"]) - utc_now() < timedelta(days=365)
    )

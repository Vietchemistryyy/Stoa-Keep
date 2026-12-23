import re

import pytest

from stoa_keep.core.users import grant_admin
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.web.quotes import OPENING_QUOTES


def links_without_button_shape(html: str) -> list[str]:
    """Các thẻ <a> có chữ mà không mang class nào vẽ thành nút hay thẻ.

    Trình duyệt sẽ gạch chân những thẻ này. Menu và tên ngày trong sổ có kiểu riêng nên bỏ qua.
    """
    html = re.sub(r"<(nav|h2)\b.*?</\1>", "", html, flags=re.DOTALL)
    return [
        link
        for link in re.findall(r"<a\b.*?</a>", html, flags=re.DOTALL)
        if re.sub(r"<[^>]*>", "", link).strip()
        and not re.search(r'class="(button|pill|brand|module-card|skip-link)\b', link)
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


@pytest.mark.parametrize("path", ["/", "/login", "/signup"])
def test_visitor_pages_have_no_underlined_links(client, path):
    assert links_without_button_shape(client.get(path).text) == []


def test_inner_pages_have_no_underlined_links(logged_in_client, db_session, make_user):
    grant_admin(db_session, logged_in_client.user.email)
    other = make_user("other@example.com")
    category = expenses.create_category(db_session, logged_in_client.user.id, "Thú cưng")
    logged_in_client.post(
        "/expenses",
        data={"amount": "50k", "category_id": category.id, "spent_on": "22/12/2026"},
    )
    for path in (
        "/",
        "/expenses?month=2026-12",
        "/expenses/day/2026-12-22",
        "/expenses/categories",
        f"/expenses/categories/{category.id}/delete",
        "/password",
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

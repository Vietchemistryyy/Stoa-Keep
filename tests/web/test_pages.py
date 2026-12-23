from stoa_keep.web.quotes import OPENING_QUOTES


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

def test_home_page_requires_login(client):
    response = client.get("/", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/"


def test_home_page_after_login(logged_in_client):
    response = logged_in_client.get("/")
    assert response.status_code == 200
    assert "Hôm nay của bạn thế nào?" in response.text
    assert "viet@example.com" in response.text

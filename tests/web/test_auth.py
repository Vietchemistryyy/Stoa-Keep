from sqlmodel import select

from stoa_keep.core.auth import SESSION_COOKIE_NAME
from stoa_keep.core.sessions import UserSession, hash_token
from stoa_keep.web.auth import LOCKED_MESSAGE, LOGIN_FAILED_MESSAGE


def post_login(client, email, password, next_path="/"):
    return client.post(
        "/login",
        data={"email": email, "password": password, "next": next_path},
        follow_redirects=False,
    )


def test_health_is_open_without_login(client):
    assert client.get("/health").status_code == 200


def test_login_page_renders(client):
    response = client.get("/login")
    assert response.status_code == 200
    assert 'name="password"' in response.text


def test_login_success_sets_secure_cookie_and_stores_only_hash(
    client, make_user, password, db_session
):
    make_user("viet@example.com")
    response = post_login(client, "Viet@Example.com", password)

    assert response.status_code == 303
    assert response.headers["location"] == "/"
    cookie_header = response.headers["set-cookie"].lower()
    assert "httponly" in cookie_header
    assert "samesite=lax" in cookie_header
    token = response.cookies[SESSION_COOKIE_NAME]
    stored = db_session.exec(select(UserSession)).one()
    assert stored.token_hash == hash_token(token)
    assert token.encode() != stored.token_hash


def test_wrong_password_and_unknown_email_get_same_message(client, make_user, password):
    make_user("viet@example.com")
    wrong_password = post_login(client, "viet@example.com", "wrong-password")
    unknown_email = post_login(client, "nobody@example.com", password)
    assert wrong_password.status_code == unknown_email.status_code == 400
    assert LOGIN_FAILED_MESSAGE in wrong_password.text
    assert LOGIN_FAILED_MESSAGE in unknown_email.text
    assert SESSION_COOKIE_NAME not in wrong_password.cookies


def test_lockout_after_five_failures(client, make_user, password):
    make_user("viet@example.com")
    for _ in range(5):
        assert post_login(client, "viet@example.com", "wrong-password").status_code == 400
    # Lần thứ sáu bị khóa, kể cả khi mật khẩu đúng
    locked = post_login(client, "viet@example.com", password)
    assert locked.status_code == 429
    assert LOCKED_MESSAGE in locked.text


def test_redirect_back_to_requested_page_after_login(client, make_user, password):
    make_user("viet@example.com")
    first = client.get("/?tab=today", follow_redirects=False)
    assert first.headers["location"] == "/login?next=/%3Ftab%3Dtoday"
    response = post_login(client, "viet@example.com", password, next_path="/?tab=today")
    assert response.headers["location"] == "/?tab=today"


def test_next_cannot_redirect_to_other_site(client, make_user, password):
    make_user("viet@example.com")
    for evil in ["https://evil.example", "//evil.example", "/\\evil.example"]:
        response = post_login(client, "viet@example.com", password, next_path=evil)
        assert response.headers["location"] == "/"


def test_logout_revokes_session_even_if_cookie_was_copied(logged_in_client, db_session):
    copied_token = logged_in_client.cookies[SESSION_COOKIE_NAME]
    response = logged_in_client.post("/logout", follow_redirects=False)
    assert response.status_code == 303
    assert db_session.exec(select(UserSession)).all() == []

    logged_in_client.cookies.set(SESSION_COOKIE_NAME, copied_token)
    assert logged_in_client.get("/", follow_redirects=False).status_code == 303


def test_garbage_cookie_is_treated_as_logged_out(client):
    client.cookies.set(SESSION_COOKIE_NAME, "not-a-real-token")
    assert client.get("/", follow_redirects=False).status_code == 303

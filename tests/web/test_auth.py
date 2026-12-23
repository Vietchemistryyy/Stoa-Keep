import re

from fastapi.testclient import TestClient
from sqlmodel import select

from stoa_keep.core.auth import SESSION_COOKIE_NAME
from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.sessions import (
    UserSession,
    create_session,
    get_user_for_token,
    hash_token,
)
from stoa_keep.core.users import User, get_user_by_email
from stoa_keep.web.auth import DEVICE_COOKIE_NAME, LOGIN_FAILED_MESSAGE


def post_login(client, email, password, next_path="/"):
    return client.post(
        "/login",
        data={"email": email, "password": password, "next": next_path},
        follow_redirects=False,
    )


def field_messages(response):
    """Thông báo đang hiện dưới từng ô, theo id của ô."""
    return dict(
        re.findall(r'<p class="field-message" id="([\w-]+)-message">(.*?)</p>', response.text)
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
    # Cookie sống lâu hơn hạn phiên, để việc gia hạn ở server có tác dụng trên trình duyệt
    assert f"max-age={400 * 24 * 3600}" in cookie_header
    token = response.cookies[SESSION_COOKIE_NAME]
    stored = db_session.exec(select(UserSession)).one()
    assert stored.token_hash == hash_token(token)
    assert token.encode() != stored.token_hash


def test_wrong_password_and_unknown_email_get_same_message(client, make_user, password):
    make_user("viet@example.com")
    wrong_password = post_login(client, "viet@example.com", "wrong-password")
    unknown_email = post_login(client, "nobody@example.com", password)
    assert wrong_password.status_code == unknown_email.status_code == 400
    assert field_messages(wrong_password) == {"password": LOGIN_FAILED_MESSAGE}
    assert field_messages(unknown_email) == {"password": LOGIN_FAILED_MESSAGE}
    assert SESSION_COOKIE_NAME not in wrong_password.cookies


def test_empty_login_says_which_field_is_missing(client):
    response = client.post("/login", data={})
    assert response.status_code == 400
    assert field_messages(response) == {
        "email": "Bạn chưa nhập email.",
        "password": "Bạn chưa nhập mật khẩu.",
    }


def test_lockout_after_five_failures(client, make_user, password):
    make_user("viet@example.com")
    for _ in range(5):
        assert post_login(client, "viet@example.com", "wrong-password").status_code == 400
    # Lần thứ sáu bị khóa, kể cả khi mật khẩu đúng
    locked = post_login(client, "viet@example.com", password)
    assert locked.status_code == 429
    assert "Đăng nhập sai quá nhiều lần" in locked.text


def post_login_from(client, ip, email, password, device_token=None):
    """Đăng nhập từ một IP khác, không mang theo cookie nào của `client` ngoài token CSRF."""
    visitor = TestClient(client.app, client=(ip, 50000), headers=client.headers)
    visitor.cookies.set("stoa_csrf", client.headers["X-CSRF-Token"])
    if device_token:
        visitor.cookies.set(DEVICE_COOKIE_NAME, device_token)
    return post_login(visitor, email, password)


def test_changing_ip_does_not_give_more_guesses_and_unknown_email_looks_the_same(
    client, make_user, password
):
    make_user("viet@example.com")
    blocked_pages = []
    for email in ("viet@example.com", "nobody@example.com"):
        for number in range(10):
            response = post_login_from(client, f"203.0.113.{number}", email, "wrong-password")
            assert response.status_code == 400
        blocked = post_login_from(client, "198.51.100.1", email, password)
        assert blocked.status_code == 429
        blocked_pages.append(blocked.text.replace(email, ""))
    assert blocked_pages[0] == blocked_pages[1]


def test_owner_still_logs_in_on_known_device_while_strangers_are_blocked(
    client, make_user, password
):
    make_user("viet@example.com")
    device_token = post_login(client, "viet@example.com", password).cookies[DEVICE_COOKIE_NAME]
    for number in range(11):
        post_login_from(client, f"203.0.113.{number}", "viet@example.com", "wrong-password")

    owner = post_login_from(client, "198.51.100.1", "viet@example.com", password, device_token)
    assert owner.status_code == 303
    # Chủ tài khoản vào được không có nghĩa là người lạ được thêm lượt
    stranger = post_login_from(client, "198.51.100.2", "viet@example.com", password)
    assert stranger.status_code == 429


def test_logging_out_keeps_the_device_known(logged_in_client):
    logged_in_client.post("/logout", follow_redirects=False)
    assert DEVICE_COOKIE_NAME in logged_in_client.cookies


def test_correct_password_of_locked_account_is_not_counted_as_guess(
    client, make_user, password, db_session
):
    user = make_user("viet@example.com")
    user.locked_at = utc_now()
    db_session.add(user)
    db_session.commit()
    for _ in range(6):
        assert post_login(client, "viet@example.com", password).status_code == 403


def test_redirect_back_to_requested_page_after_login(client, make_user, password):
    make_user("viet@example.com")
    first = client.get("/expenses?month=2026-12", follow_redirects=False)
    assert first.headers["location"] == "/login?next=/expenses%3Fmonth%3D2026-12"
    response = post_login(client, "viet@example.com", password, next_path="/expenses?month=2026-12")
    assert response.headers["location"] == "/expenses?month=2026-12"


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
    assert logged_in_client.get("/expenses", follow_redirects=False).status_code == 303


def test_garbage_cookie_is_treated_as_logged_out(client):
    client.cookies.set(SESSION_COOKIE_NAME, "not-a-real-token")
    assert client.get("/expenses", follow_redirects=False).status_code == 303


# ---------- Đăng ký ----------


def post_signup(client, email, password, confirmation=None):
    return client.post(
        "/signup",
        data={
            "email": email,
            "password": password,
            "password_confirmation": password if confirmation is None else confirmation,
        },
        follow_redirects=False,
    )


def test_signup_creates_account_and_logs_in(client, password, db_session):
    response = post_signup(client, "New@Example.com", password)
    assert response.status_code == 303
    assert response.headers["location"] == "/"
    assert get_user_by_email(db_session, "new@example.com") is not None
    assert "new@example.com" in client.get("/").text
    # Tài khoản mới có sẵn danh mục mặc định như khi tạo bằng lệnh
    assert "Ăn uống" in client.get("/expenses").text


def test_signup_errors_keep_email_and_create_nothing(client, password, db_session):
    mismatch = post_signup(client, "new@example.com", password, "another-password")
    too_short = post_signup(client, "new@example.com", "short")
    too_long = post_signup(client, "new@example.com", "a" * 129)
    invalid_email = post_signup(client, "not-an-email", password)

    assert field_messages(mismatch) == {
        "password_confirmation": "Hai lần nhập mật khẩu không khớp."
    }
    assert field_messages(too_short) == {
        "password": "Mật khẩu quá ngắn: mới 5 ký tự, cần ít nhất 10 ký tự."
    }
    assert field_messages(too_long) == {
        "password": "Mật khẩu quá dài: 129 ký tự, tối đa 128 ký tự."
    }
    assert field_messages(invalid_email) == {
        "email": "Email chưa đúng dạng. Ví dụ đúng: ten@example.com."
    }
    for response in (mismatch, too_short, too_long, invalid_email):
        assert response.status_code == 400
        assert SESSION_COOKIE_NAME not in response.cookies
    assert 'value="new@example.com"' in mismatch.text
    assert password not in mismatch.text
    assert db_session.exec(select(User)).all() == []


def test_signup_reports_every_field_at_once(client):
    response = post_signup(client, "", "short", "other")
    assert set(field_messages(response)) == {"email", "password", "password_confirmation"}
    assert response.text.count('aria-invalid="true"') == 3


def test_signup_rejects_registered_email(client, make_user, password):
    make_user("viet@example.com")
    response = post_signup(client, "Viet@example.com", "another-password")
    assert response.status_code == 400
    assert "Email này đã được đăng ký" in field_messages(response)["email"]


def test_signup_is_throttled(client, make_user, password):
    make_user("viet@example.com")
    for _ in range(10):
        assert post_signup(client, "viet@example.com", password).status_code == 400
    locked = post_signup(client, "new@example.com", password)
    assert locked.status_code == 429
    assert "đăng ký quá nhiều lần" in locked.text


def test_typing_mistakes_do_not_lock_signup(client, password):
    for _ in range(11):
        assert post_signup(client, "new@example.com", "short").status_code == 400
    assert post_signup(client, "new@example.com", password).status_code == 303


def test_signup_can_be_disabled(client, password, monkeypatch):
    monkeypatch.setenv("STOA_SIGNUP_ENABLED", "false")
    get_settings.cache_clear()
    assert client.get("/signup").status_code == 404
    assert post_signup(client, "new@example.com", password).status_code == 404
    assert 'href="/signup"' not in client.get("/").text
    assert 'href="/signup"' not in client.get("/login").text


def test_logged_in_user_skips_login_and_signup_pages(logged_in_client):
    for path in ("/login", "/signup"):
        response = logged_in_client.get(path, follow_redirects=False)
        assert response.status_code == 303
        assert response.headers["location"] == "/"


def post_password_change(client, current_password, new_password):
    return client.post(
        "/password",
        data={
            "current_password": current_password,
            "password": new_password,
            "password_confirmation": new_password,
        },
        follow_redirects=False,
    )


def test_password_page_needs_login(client):
    assert client.get("/password", follow_redirects=False).status_code == 303


def test_changing_password_logs_out_other_devices(logged_in_client, db_session, password):
    other_device = create_session(db_session, logged_in_client.user)
    response = post_password_change(logged_in_client, password, "a-brand-new-password")
    assert response.status_code == 303
    assert logged_in_client.get("/expenses", follow_redirects=False).status_code == 200
    db_session.expire_all()
    assert get_user_for_token(db_session, other_device) is None


def test_password_change_explains_each_problem(logged_in_client, password):
    wrong = post_password_change(logged_in_client, "wrong-password", "a-brand-new-password")
    assert field_messages(wrong)["current_password"] == "Mật khẩu hiện tại không đúng."
    short = post_password_change(logged_in_client, password, "short")
    assert "quá ngắn" in field_messages(short)["password"]
    same = post_password_change(logged_in_client, password, password)
    assert "phải khác" in field_messages(same)["password"]


def test_password_change_is_blocked_after_too_many_wrong_passwords(logged_in_client, password):
    for _ in range(5):
        post_password_change(logged_in_client, "wrong-password", "a-brand-new-password")
    blocked = post_password_change(logged_in_client, password, "a-brand-new-password")
    assert blocked.status_code == 429

import re
from datetime import UTC, date, datetime

import pytest

from stoa_keep.core import administration
from stoa_keep.core.administration import list_recent_actions
from stoa_keep.core.money import Money
from stoa_keep.core.sessions import create_session, get_user_for_token
from stoa_keep.core.users import get_user, get_user_by_email, grant_admin
from stoa_keep.modules.expenses import service as expenses

ACCOUNT_OPERATIONS = ("reset-password", "lock", "unlock", "delete")


@pytest.fixture
def admin_client(logged_in_client, db_session):
    grant_admin(db_session, logged_in_client.user.email)
    return logged_in_client


def test_admin_sees_every_account(admin_client, make_user):
    make_user("other@example.com")
    page = admin_client.get("/admin")
    assert page.status_code == 200
    assert "viet@example.com" in page.text
    assert "other@example.com" in page.text
    assert "<dt>Tài khoản</dt><dd>2</dd>" in page.text


def test_account_creation_date_uses_admin_timezone(admin_client, db_session):
    admin_client.user.created_at = datetime(2026, 12, 21, 18, 0, tzinfo=UTC)
    db_session.add(admin_client.user)
    db_session.commit()
    assert "Tạo ngày 22/12/2026" in admin_client.get("/admin").text


def test_account_list_does_not_expose_password_hash(admin_client):
    assert "argon2" not in admin_client.get("/admin").text


def test_normal_user_gets_404_from_admin_page(logged_in_client):
    page = logged_in_client.get("/admin")
    assert page.status_code == 404
    assert "viet@example.com" not in page.text


def test_visitor_is_redirected_to_login_from_admin_page(client):
    response = client.get("/admin", follow_redirects=False)
    assert response.status_code == 303
    assert response.headers["location"] == "/login?next=/admin"


def test_admin_link_is_hidden_from_normal_user(logged_in_client):
    assert 'href="/admin"' not in logged_in_client.get("/").text


def test_admin_link_is_shown_to_admin(admin_client):
    assert 'href="/admin"' in admin_client.get("/").text


def test_signup_form_cannot_create_admin(client, db_session, password):
    response = client.post(
        "/signup",
        data={
            "email": "sneaky@example.com",
            "password": password,
            "password_confirmation": password,
            "is_admin": "true",
        },
        follow_redirects=False,
    )
    assert response.status_code == 303
    assert get_user_by_email(db_session, "sneaky@example.com").is_admin is False
    assert client.get("/admin").status_code == 404


@pytest.fixture
def run_operation(admin_client, password):
    """Gửi một thao tác lên tài khoản, mặc định kèm đúng mật khẩu của admin."""

    def _run_operation(user_id, operation, admin_password=password):
        return admin_client.post(
            f"/admin/accounts/{user_id}/{operation}",
            data={"admin_password": admin_password},
            follow_redirects=False,
        )

    return _run_operation


def temporary_password_in(page) -> str:
    return re.search(r"<code>(.+?)</code>", page.text)[1]


@pytest.mark.parametrize("operation", ACCOUNT_OPERATIONS)
def test_confirmation_page_names_the_account(operation, admin_client, make_user):
    other = make_user("other@example.com")
    page = admin_client.get(f"/admin/accounts/{other.id}/{operation}")
    assert page.status_code == 200
    assert "other@example.com" in page.text
    assert 'name="admin_password"' in page.text


@pytest.mark.parametrize("operation", ACCOUNT_OPERATIONS)
@pytest.mark.parametrize(
    ("admin_password", "message"),
    [("", "Bạn chưa nhập mật khẩu"), ("wrong-password", "Mật khẩu của bạn không đúng")],
)
def test_operation_needs_admin_password(
    operation, admin_password, message, run_operation, make_user, db_session
):
    other = make_user("other@example.com")
    old_hash = other.password_hash
    response = run_operation(other.id, operation, admin_password)
    assert response.status_code == 400
    assert message in response.text
    db_session.refresh(other)
    assert (other.password_hash, other.locked_at) == (old_hash, None)
    assert list_recent_actions(db_session) == []


def test_operations_are_blocked_after_too_many_wrong_passwords(run_operation, make_user):
    other = make_user("other@example.com")
    for _ in range(5):
        run_operation(other.id, "lock", "wrong-password")
    assert run_operation(other.id, "lock").status_code == 429


@pytest.mark.parametrize("operation", ACCOUNT_OPERATIONS)
def test_normal_user_cannot_run_operations(
    operation, logged_in_client, make_user, password, db_session
):
    other = make_user("other@example.com")
    response = logged_in_client.post(
        f"/admin/accounts/{other.id}/{operation}", data={"admin_password": password}
    )
    assert response.status_code == 404
    assert get_user(db_session, other.id) is not None
    assert list_recent_actions(db_session) == []


@pytest.mark.parametrize("operation", ACCOUNT_OPERATIONS)
def test_admin_cannot_operate_on_own_account(operation, admin_client, run_operation, db_session):
    admin_id = admin_client.user.id
    assert admin_client.get(f"/admin/accounts/{admin_id}/{operation}").status_code == 404
    assert run_operation(admin_id, operation).status_code == 404
    assert get_user(db_session, admin_id).locked_at is None


def test_reset_password_forces_owner_to_choose_new_one(
    run_operation, client, make_user, password, log_in
):
    other = make_user("other@example.com")
    page = run_operation(other.id, "reset-password")
    temporary_password = temporary_password_in(page)
    assert page.status_code == 200
    assert page.headers["cache-control"] == "no-store"
    assert temporary_password not in client.get("/admin").text

    client.post("/logout")
    assert (
        client.post("/login", data={"email": other.email, "password": password}).status_code == 400
    )
    log_in(client, other.email, temporary_password)
    for path in ("/", "/expenses", "/login"):
        response = client.get(path, follow_redirects=False)
        assert (response.status_code, response.headers["location"]) == (303, "/password")

    response = client.post(
        "/password",
        data={
            "current_password": temporary_password,
            "password": "my-own-new-password",
            "password_confirmation": "my-own-new-password",
        },
        follow_redirects=False,
    )
    assert (response.status_code, response.headers["location"]) == (303, "/")
    assert client.get("/expenses", follow_redirects=False).status_code == 200


def test_locked_user_is_logged_out_and_cannot_log_in(
    run_operation, client, make_user, password, db_session
):
    other = make_user("other@example.com")
    token = create_session(db_session, other)
    assert run_operation(other.id, "lock").status_code == 303
    assert "Đã khóa" in client.get("/admin").text
    db_session.expire_all()
    assert get_user_for_token(db_session, token) is None

    client.post("/logout")
    response = client.post("/login", data={"email": other.email, "password": password})
    assert response.status_code == 403
    assert "đang bị khóa" in response.text
    wrong_password = client.post(
        "/login", data={"email": other.email, "password": "wrong-password"}
    )
    assert "đang bị khóa" not in wrong_password.text


def test_unlocked_user_can_log_in_again(run_operation, client, make_user, password, log_in):
    other = make_user("other@example.com")
    run_operation(other.id, "lock")
    run_operation(other.id, "unlock")
    client.post("/logout")
    log_in(client, other.email, password)


def test_delete_account_removes_its_data_only(run_operation, admin_client, make_user, db_session):
    other = make_user("other@example.com")
    other_id = other.id
    for user in (other, admin_client.user):
        category = expenses.list_categories(db_session, user.id)[0]
        expenses.create_expense(
            db_session,
            user,
            expenses.ExpenseDraft(
                category_id=category.id,
                amount=Money(50_000, "VND"),
                note=None,
                spent_on=date(2026, 12, 22),
            ),
        )
    assert run_operation(other_id, "delete").status_code == 303
    db_session.expire_all()
    assert get_user(db_session, other_id) is None
    assert expenses.list_recent_expenses(db_session, other_id) == []
    assert len(expenses.list_recent_expenses(db_session, admin_client.user.id)) == 1
    assert "đã xóa tài khoản other@example.com" in admin_client.get("/admin").text


def test_operation_on_missing_account_returns_404(run_operation):
    assert run_operation(999_999, "delete").status_code == 404


def test_admin_who_lost_permission_midway_gets_404(run_operation, make_user, monkeypatch):
    other = make_user("other@example.com")

    def refuse(session, admin, target_id):
        raise administration.AdminRequiredError

    monkeypatch.setattr(administration, "lock_account", refuse)
    assert run_operation(other.id, "lock").status_code == 404


def test_admin_closes_and_opens_signup(admin_client, client):
    admin_client.post("/admin/signup", data={"allowed": "false"})
    assert "Đăng ký đang đóng" in admin_client.get("/admin").text
    client.post("/logout")
    assert client.get("/signup").status_code == 404
    assert client.post("/signup", data={"email": "new@example.com"}).status_code == 404
    assert 'href="/signup"' not in client.get("/").text
    assert 'href="/signup"' not in client.get("/login").text


def test_normal_user_cannot_change_signup(logged_in_client, client):
    response = logged_in_client.post("/admin/signup", data={"allowed": "false"})
    assert response.status_code == 404
    client.post("/logout")
    assert client.get("/signup").status_code == 200

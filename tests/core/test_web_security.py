import asyncio
import re
from pathlib import Path

import pytest
from fastapi.testclient import TestClient
from uvicorn.config import Config

from stoa_keep import cli
from stoa_keep.core.config import Settings, get_settings
from stoa_keep.main import create_app

TEMPLATES = sorted((Path(__file__).parents[2] / "src" / "stoa_keep").rglob("*.html"))
TOKEN_FIELD = re.compile(r'name="csrf_token" value="([^"]+)"')


@pytest.fixture
def visitor(migrated_database):
    """Trình duyệt mới: chưa có cookie nào và không tự gửi token như fixture `client`."""
    with TestClient(create_app()) as test_client:
        yield test_client


@pytest.fixture
def server_environment(monkeypatch):
    """Cấu hình như khi chạy trên server thật, sau proxy lo HTTPS."""
    monkeypatch.setenv("STOA_ENV", "production")
    monkeypatch.setenv("STOA_SECRET_KEY", "khoa-chi-dung-trong-test")
    monkeypatch.setenv("STOA_ALLOWED_HOSTS", "stoa.example.com, www.stoa.example.com")
    get_settings.cache_clear()


@pytest.fixture
def server_client(server_environment, migrated_database):
    with TestClient(create_app(), base_url="https://stoa.example.com") as test_client:
        yield test_client


@pytest.mark.parametrize("path", ["/", "/health", "/static/style.css", "/khong-co-trang-nay"])
def test_every_response_has_security_headers(visitor, path):
    headers = visitor.get(path).headers
    assert headers["x-content-type-options"] == "nosniff"
    assert headers["referrer-policy"] == "same-origin"
    assert headers["x-frame-options"] == "DENY"
    assert "camera=()" in headers["permissions-policy"]
    assert "strict-transport-security" not in headers  # máy local dùng HTTP


def test_content_security_policy_only_allows_scripts_and_styles_from_the_app(visitor):
    policy = dict(
        directive.split(" ", 1)
        for directive in visitor.get("/").headers["content-security-policy"].split("; ")
    )
    assert policy["script-src"] == "'self'"
    assert policy["style-src"] == "'self'"
    assert policy["frame-ancestors"] == "'none'"


def test_server_error_response_has_security_headers(migrated_database):
    app = create_app()

    @app.get("/broken")
    def broken() -> None:
        raise RuntimeError("hong")

    with TestClient(app, raise_server_exceptions=False) as client:
        response = client.get("/broken")
    assert response.status_code == 500
    assert response.headers["x-frame-options"] == "DENY"
    assert "content-security-policy" in response.headers


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda path: path.name)
def test_templates_follow_the_content_security_policy(path):
    """Script và CSS viết thẳng trong HTML sẽ bị trình duyệt chặn âm thầm."""
    html = path.read_text(encoding="utf-8")
    assert not re.search(r"<script(?![^>]*\bsrc=)", html)
    assert "<style" not in html
    assert not re.search(r"\son[a-z]+=", html)


@pytest.mark.parametrize("path", TEMPLATES, ids=lambda path: path.name)
def test_every_post_form_carries_a_csrf_token(path):
    """Form GET không cần mã, và mã nằm trong địa chỉ thì dễ lộ."""
    html = path.read_text(encoding="utf-8")
    forms = re.findall(r'<form\b(?! method="get").*?</form>', html, flags=re.DOTALL)
    for form in forms:
        assert 'name="csrf_token" value="{{ csrf_token }}"' in form, form.splitlines()[0]


def test_form_with_token_from_the_page_is_accepted(visitor, make_user, password):
    user = make_user()
    page = visitor.get("/login")
    assert "httponly" in page.headers["set-cookie"].lower()
    assert "samesite=lax" in page.headers["set-cookie"].lower()
    response = visitor.post(
        "/login",
        data={
            "email": user.email,
            "password": password,
            "csrf_token": TOKEN_FIELD.search(page.text)[1],
        },
        follow_redirects=False,
    )
    assert response.status_code == 303


def test_token_can_be_sent_in_a_header(visitor):
    token = TOKEN_FIELD.search(visitor.get("/login").text)[1]
    response = visitor.post("/logout", headers={"X-CSRF-Token": token}, follow_redirects=False)
    assert response.status_code == 303


def test_token_stays_the_same_so_other_tabs_keep_working(visitor):
    first_tab = TOKEN_FIELD.search(visitor.get("/login").text)[1]
    second_page = visitor.get("/signup")
    assert TOKEN_FIELD.search(second_page.text)[1] == first_tab
    assert "set-cookie" not in second_page.headers


@pytest.mark.parametrize("form", [{}, {"csrf_token": ""}, {"csrf_token": "token-tu-che"}])
def test_form_without_the_right_token_is_refused(visitor, form):
    visitor.get("/login")
    response = visitor.post("/logout", data=form, follow_redirects=False)
    assert response.status_code == 403


def test_form_is_refused_when_the_browser_has_no_cookie(visitor):
    response = visitor.post("/logout", data={"csrf_token": "x"}, follow_redirects=False)
    assert response.status_code == 403


def test_refused_form_changes_nothing(logged_in_client):
    del logged_in_client.headers["X-CSRF-Token"]
    refused = logged_in_client.post("/expenses/categories", data={"name": "Tu trang khac"})
    assert refused.status_code == 403
    assert "Tu trang khac" not in logged_in_client.get("/expenses/categories").text


def test_static_files_do_not_set_a_cookie(visitor):
    assert "set-cookie" not in visitor.get("/static/style.css").headers


@pytest.mark.parametrize("environment", ["develop", "staging", "production"])
@pytest.mark.parametrize("path", ["/docs", "/redoc", "/openapi.json"])
def test_api_docs_are_not_available_on_any_server(
    server_environment, migrated_database, monkeypatch, environment, path
):
    monkeypatch.setenv("STOA_ENV", environment)
    get_settings.cache_clear()
    with TestClient(create_app(), base_url="https://stoa.example.com") as client:
        assert client.get(path).status_code == 404


def test_unknown_host_is_blocked_on_a_server(server_client):
    response = server_client.get("/", headers={"host": "trang-gia-mao.example"})
    assert response.status_code == 400
    assert response.headers["x-frame-options"] == "DENY"


def test_server_sends_strict_transport_security_and_host_only_cookie(server_client):
    response = server_client.get("/login")
    assert response.status_code == 200
    assert response.headers["strict-transport-security"] == "max-age=31536000"
    assert response.headers["set-cookie"].startswith("__Host-stoa_csrf=")
    assert "; Secure" in response.headers["set-cookie"]


def test_server_moves_http_to_https(server_client):
    response = server_client.get("http://stoa.example.com/login", follow_redirects=False)
    assert response.status_code == 307
    assert response.headers["location"] == "https://stoa.example.com/login"


def test_health_check_works_over_plain_http_and_internal_address(server_client):
    response = server_client.get("http://127.0.0.1:8000/health", follow_redirects=False)
    assert response.status_code == 200


@pytest.mark.parametrize("hosts", [None, "", " , ", "*"])
def test_server_does_not_start_without_allowed_hosts(server_environment, monkeypatch, hosts):
    if hosts is None:
        monkeypatch.delenv("STOA_ALLOWED_HOSTS")
    else:
        monkeypatch.setenv("STOA_ALLOWED_HOSTS", hosts)
    with pytest.raises(RuntimeError, match="STOA_ALLOWED_HOSTS"):
        get_settings()


def test_allowed_hosts_are_read_from_a_comma_separated_list(server_environment):
    assert Settings().allowed_hosts == ["stoa.example.com", "www.stoa.example.com"]


@pytest.mark.parametrize(
    ("trusted_proxies", "client_ip", "scheme"),
    [("10.0.0.0/8", "203.0.113.7", "https"), ("127.0.0.1", "10.0.0.5", "http")],
)
def test_forwarded_headers_are_only_read_from_trusted_proxies(
    monkeypatch, trusted_proxies, client_ip, scheme
):
    """Chạy đúng cấu hình mà lệnh `stoa-keep` đưa cho uvicorn, chỉ thay app và không mở cổng."""
    monkeypatch.setenv("STOA_FORWARDED_ALLOW_IPS", trusted_proxies)
    get_settings.cache_clear()
    started_with = {}
    monkeypatch.setattr("uvicorn.run", lambda app, **options: started_with.update(options))
    cli.main([])
    assert started_with["server_header"] is False

    seen = {}

    async def show_client(scope, receive, send):
        seen.update(ip=scope["client"][0], scheme=scope["scheme"])

    config = Config(show_client, **(started_with | {"reload": False, "log_config": None}))
    config.load()
    scope = {
        "type": "http",
        "scheme": "http",
        "client": ("10.0.0.5", 4321),
        "headers": [(b"x-forwarded-for", b"203.0.113.7"), (b"x-forwarded-proto", b"https")],
    }
    asyncio.run(config.loaded_app(scope, None, None))
    assert seen == {"ip": client_ip, "scheme": scheme}

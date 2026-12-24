"""Kiểm tra cấu hình server trong render.yaml mà không cần Render."""

import asyncio
from pathlib import Path

import pytest
import yaml
from cryptography.fernet import Fernet
from uvicorn.middleware.proxy_headers import ProxyHeadersMiddleware

from stoa_keep.core.config import get_settings

BLUEPRINT = yaml.safe_load((Path(__file__).parent.parent / "render.yaml").read_text("utf-8"))
SHARED_VARIABLES = {
    variable["key"]: str(variable["value"]) for variable in BLUEPRINT["envVarGroups"][0]["envVars"]
}


@pytest.mark.parametrize("service", BLUEPRINT["services"], ids=lambda service: service["name"])
def test_each_service_starts_once_the_database_url_is_filled_in(service, monkeypatch):
    own_variables = {
        variable["key"]: variable.get("value", "render-tu-sinh-hoac-hoi-luc-tao")
        for variable in service["envVars"]
        if "key" in variable
    }
    # Biến này không bắt buộc, nhưng đã điền thì phải là khóa thật
    own_variables["STOA_MESSAGE_ENCRYPTION_KEY"] = Fernet.generate_key().decode()
    for name, value in (SHARED_VARIABLES | own_variables).items():
        monkeypatch.setenv(name, value)
    get_settings.cache_clear()
    settings = get_settings()
    assert settings.allowed_hosts == [f"{service['name']}.onrender.com"]
    assert service["image"]["url"].endswith(f":{settings.env}")
    assert not settings.allows_signup


def _client_ip_seen_by_app(forwarded_for: str) -> str:
    seen = {}

    async def app(scope, receive, send):
        seen["ip"] = scope["client"][0]

    scope = {
        "type": "http",
        "scheme": "http",
        "client": ("127.0.0.1", 40000),
        "headers": [(b"x-forwarded-for", forwarded_for.encode())],
    }
    proxy = ProxyHeadersMiddleware(app, SHARED_VARIABLES["STOA_FORWARDED_ALLOW_IPS"])
    asyncio.run(proxy(scope, None, None))
    return seen["ip"]


@pytest.mark.parametrize("visitor", ["203.0.113.7", "2001:db8::7"])
def test_app_sees_the_visitor_behind_cloudflare_and_render(visitor):
    assert _client_ip_seen_by_app(f"{visitor}, 172.68.147.142, 10.21.4.9") == visitor


def test_visitor_cannot_pretend_to_have_another_ip():
    """Khách tự gửi X-Forwarded-For thì giá trị đó nằm bên trái IP thật do Cloudflare thêm vào."""
    chain = "198.51.100.1, 203.0.113.7, 172.68.147.142, 10.21.4.9"
    assert _client_ip_seen_by_app(chain) == "203.0.113.7"

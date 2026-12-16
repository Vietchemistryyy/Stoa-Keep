from pydantic import SecretStr

from stoa_keep.config import Settings


def test_health(client):
    r = client.get("/health")
    assert r.status_code == 200
    assert r.json()["status"] == "ok"


def test_home_page(client):
    r = client.get("/")
    assert r.status_code == 200
    assert "Stoa Keep" in r.text


def test_secret_not_leaked_in_repr():
    s = Settings(secret_key=SecretStr("super-secret-value"))
    assert "super-secret-value" not in repr(s)

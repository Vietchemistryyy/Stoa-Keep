import pytest

from stoa_keep.core.config import get_settings


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_does_not_reveal_version_or_commit(client):
    assert client.get("/health").json() == {"status": "ok"}


@pytest.mark.parametrize(("asked", "expected"), [("commit-vua-deploy", True), ("ban-cu", False)])
def test_health_confirms_the_commit_that_deploy_asks_about(client, monkeypatch, asked, expected):
    monkeypatch.setenv("STOA_REVISION", "commit-vua-deploy")
    get_settings.cache_clear()
    response = client.get("/health", params={"revision": asked})
    assert response.json() == {"status": "ok", "is_running_revision": expected}

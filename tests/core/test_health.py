from stoa_keep.core.config import get_settings


def test_health(client):
    response = client.get("/health")
    assert response.status_code == 200
    assert response.json()["status"] == "ok"


def test_health_tells_which_commit_is_running(client, monkeypatch):
    monkeypatch.setenv("STOA_REVISION", "commit-vua-deploy")
    get_settings.cache_clear()
    assert client.get("/health").json()["revision"] == "commit-vua-deploy"

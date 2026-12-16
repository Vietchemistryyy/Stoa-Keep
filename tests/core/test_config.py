from pydantic import SecretStr

from stoa_keep.core.config import Settings


def test_secret_not_leaked_in_repr():
    settings = Settings(secret_key=SecretStr("super-secret-value"))
    assert "super-secret-value" not in repr(settings)


def test_ai_api_key_not_leaked_in_repr():
    settings = Settings(ai_api_key=SecretStr("ai-secret-value"))
    assert "ai-secret-value" not in repr(settings)

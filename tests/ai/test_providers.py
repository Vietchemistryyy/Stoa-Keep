import asyncio

import pytest

from stoa_keep.ai import AIDisabledError, ChatMessage, get_ai_provider
from stoa_keep.core.config import Settings


def test_default_provider_is_disabled():
    provider = get_ai_provider(Settings())
    assert provider.name == "disabled"


def test_disabled_provider_raises_clear_error():
    provider = get_ai_provider(Settings())
    with pytest.raises(AIDisabledError):
        asyncio.run(provider.complete([ChatMessage(role="user", content="xin chào")]))

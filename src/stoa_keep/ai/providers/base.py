from collections.abc import Sequence
from typing import Protocol

from stoa_keep.ai.types import ChatMessage


class AIProvider(Protocol):
    """Interface mọi nhà cung cấp AI phải theo."""

    name: str

    async def complete(self, messages: Sequence[ChatMessage], *, max_tokens: int = 1024) -> str:
        """Gửi hội thoại, trả về câu trả lời dạng text."""
        ...

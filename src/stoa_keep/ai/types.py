from dataclasses import dataclass
from typing import Literal

ChatRole = Literal["system", "user", "assistant"]


@dataclass(frozen=True, slots=True)
class ChatMessage:
    role: ChatRole
    content: str


class AIError(Exception):
    """Lỗi chung của module AI."""


class AIDisabledError(AIError):
    """Gọi tính năng AI khi STOA_AI_PROVIDER=disabled."""

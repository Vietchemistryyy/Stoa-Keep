from collections.abc import Sequence

from stoa_keep.ai.types import AIDisabledError, ChatMessage


class DisabledProvider:
    """Provider mặc định khi chưa cấu hình AI: mọi lời gọi đều báo lỗi rõ ràng."""

    name = "disabled"

    async def complete(self, messages: Sequence[ChatMessage], *, max_tokens: int = 1024) -> str:
        raise AIDisabledError("Tính năng AI đang tắt. Đặt STOA_AI_PROVIDER trong .env để bật.")

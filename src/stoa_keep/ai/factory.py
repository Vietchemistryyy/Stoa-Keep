from stoa_keep.ai.providers.base import AIProvider
from stoa_keep.ai.providers.disabled import DisabledProvider
from stoa_keep.core.config import Settings, get_settings


def get_ai_provider(settings: Settings | None = None) -> AIProvider:
    """Trả về provider theo STOA_AI_PROVIDER. Dùng làm dependency trong FastAPI."""
    settings = settings or get_settings()
    match settings.ai_provider:
        case "disabled":
            return DisabledProvider()
    raise ValueError(f"STOA_AI_PROVIDER không hợp lệ: {settings.ai_provider}")

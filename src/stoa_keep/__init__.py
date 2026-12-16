"""Stoa Keep: nơi cất giữ một ngày của bạn."""

__version__ = "0.1.0"


def main() -> None:
    """Chạy server bằng lệnh `uv run stoa-keep`."""
    import uvicorn

    from stoa_keep.core.config import get_settings

    settings = get_settings()
    uvicorn.run(
        "stoa_keep.main:app",
        host=settings.host,
        port=settings.port,
        reload=settings.debug,
    )

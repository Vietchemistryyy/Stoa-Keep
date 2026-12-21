"""Điểm vào của web app: tạo FastAPI app và gắn các router."""

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from stoa_keep import __version__
from stoa_keep.core import health
from stoa_keep.core.config import get_settings
from stoa_keep.web import pages
from stoa_keep.web.templating import WEB_DIR


def register_module_hooks() -> None:
    """Đăng ký hook của các module vào `core` (ví dụ tạo dữ liệu mặc định khi tạo user).

    Gọi cả khi chạy web lẫn khi chạy lệnh dòng lệnh, để hai đường tạo user cho cùng kết quả.
    """


def create_app() -> FastAPI:
    settings = get_settings()
    register_module_hooks()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        # Tắt trang tài liệu API khi chạy production để không lộ cấu trúc
        docs_url=None if settings.is_production else "/docs",
        redoc_url=None,
        openapi_url=None if settings.is_production else "/openapi.json",
    )
    app.mount("/static", StaticFiles(directory=WEB_DIR / "static"), name="static")
    app.include_router(health.router)
    app.include_router(pages.router)
    # Router của các module nghiệp vụ (stoa_keep.modules.*) đăng ký tại đây.
    return app


app = create_app()

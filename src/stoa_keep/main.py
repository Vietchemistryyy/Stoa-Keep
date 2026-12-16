"""Điểm vào của web app: tạo FastAPI app và gắn các router."""

from contextlib import asynccontextmanager

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from stoa_keep import __version__
from stoa_keep.core import health
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import init_db
from stoa_keep.web import pages
from stoa_keep.web.templating import WEB_DIR


@asynccontextmanager
async def lifespan(_: FastAPI):
    init_db()
    yield


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title=settings.app_name,
        version=__version__,
        lifespan=lifespan,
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

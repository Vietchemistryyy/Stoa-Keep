"""Điểm vào của web app: tạo FastAPI app và gắn các router."""

from contextlib import asynccontextmanager
from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

from stoa_keep import __version__
from stoa_keep.config import get_settings
from stoa_keep.db import init_db
from stoa_keep.routers import health, pages

BASE_DIR = Path(__file__).parent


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
    app.mount("/static", StaticFiles(directory=BASE_DIR / "static"), name="static")
    app.include_router(health.router)
    app.include_router(pages.router)
    return app


app = create_app()

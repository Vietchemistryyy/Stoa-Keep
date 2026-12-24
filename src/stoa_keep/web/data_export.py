"""Tải toàn bộ dữ liệu của mình về máy (CORE-04). Logic nằm ở `core.data_export`."""

from collections.abc import Iterator
from tempfile import TemporaryFile
from typing import IO

from fastapi import APIRouter, Request
from fastapi.concurrency import run_in_threadpool
from fastapi.responses import StreamingResponse
from sqlmodel import Session

from stoa_keep.core.auth import get_authenticated_user, get_current_user
from stoa_keep.core.data_export import write_export
from stoa_keep.core.db import get_database_slots, get_engine
from stoa_keep.core.users import logical_today_for

router = APIRouter(tags=["export"])


def _build_export(request: Request) -> tuple[IO[bytes], str]:
    """File tạm trên ổ đĩa, tự mất khi đóng, và tên file người dùng sẽ thấy."""
    with Session(get_engine()) as session:
        user = get_current_user(get_authenticated_user(request, session))
        file = TemporaryFile()
        try:
            write_export(session, user, file)
        except BaseException:
            file.close()
            raise
        return file, f"stoa-keep-{logical_today_for(user)}.zip"


@router.get("/export")
async def export_data(request: Request) -> StreamingResponse:
    """Không dùng `CurrentUser`, vì dependency đó giữ lượt dùng database tới khi gửi xong.

    File có thể nặng hàng chục MB, và chỉ vài người tải bằng mạng chậm là cả app phải chờ.
    """
    async with get_database_slots():
        file, file_name = await run_in_threadpool(_build_export, request)
    size = file.tell()
    file.seek(0)

    def chunks() -> Iterator[bytes]:
        with file:
            while chunk := file.read(64 * 1024):
                yield chunk

    return StreamingResponse(
        chunks(),
        media_type="application/zip",
        headers={
            "Content-Disposition": f'attachment; filename="{file_name}"',
            "Content-Length": str(size),
            "Cache-Control": "no-store",
        },
    )

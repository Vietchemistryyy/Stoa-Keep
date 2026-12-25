from fastapi import APIRouter

from stoa_keep.core.config import get_settings

router = APIRouter(tags=["system"])


@router.get("/health")
def health(revision: str | None = None) -> dict[str, str | bool]:
    """Kiểm tra server còn sống (dùng cho hosting, Docker healthcheck, monitoring).

    Không tự nói đang chạy bản nào, vì ai cũng mở được trang này. Deploy gửi kèm commit cần kiểm
    tra và chỉ nhận lại đúng hay sai.
    """
    if revision is None:
        return {"status": "ok"}
    return {"status": "ok", "is_running_revision": revision == get_settings().revision}

from fastapi import APIRouter

from stoa_keep import __version__

router = APIRouter(tags=["system"])


@router.get("/health")
def health() -> dict[str, str]:
    """Kiểm tra server còn sống (dùng cho hosting, Docker healthcheck, monitoring)."""
    return {"status": "ok", "version": __version__}

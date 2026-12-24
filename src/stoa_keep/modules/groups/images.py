"""Kiểm tra và thu nhỏ ảnh gửi trong nhóm trước khi lưu (ADR-0017)."""

from dataclasses import dataclass
from io import BytesIO

from PIL import Image, ImageOps

from stoa_keep.core.pictures import InvalidPictureError, open_picture


@dataclass(frozen=True)
class PreparedImage:
    content: bytes
    content_type: str
    width: int
    height: int


def _check_file_size(content: bytes) -> None:
    """Trình duyệt đã thu nhỏ ảnh trước khi gửi, nên file nặng hơn mức này là gửi thẳng ảnh gốc."""
    kilobytes = -(-len(content) // 1024)
    if kilobytes > 500:
        size = (
            f"{kilobytes / 1024:.1f} MB".replace(".", ",")
            if kilobytes > 1000
            else f"{kilobytes} KB"
        )
        raise InvalidPictureError(f"File này nặng {size}, tối đa 500 KB")


def _check_gif(picture: Image.Image, content: bytes) -> PreparedImage:
    """GIF giữ nguyên file gốc: vẽ lại từng khung hình quá chậm với 0,1 CPU của máy chủ."""
    if max(picture.size) > 800:
        raise InvalidPictureError("GIF lớn quá, tối đa 800 x 800 điểm ảnh")
    if getattr(picture, "n_frames", 1) > 300:
        raise InvalidPictureError("GIF dài quá, tối đa 300 khung hình")
    picture.seek(0)
    picture.load()
    return PreparedImage(content, "image/gif", *picture.size)


def prepare_group_image(content: bytes) -> PreparedImage:
    """Ảnh tĩnh được vẽ lại thành WebP cạnh dài tối đa 1280 điểm, không kèm vị trí chụp."""
    _check_file_size(content)
    with open_picture(content, formats=("JPEG", "PNG", "WEBP", "GIF")) as picture:
        if picture.format == "GIF":
            return _check_gif(picture, content)
        has_transparency = picture.has_transparency_data
        picture.thumbnail((1280, 1280))
        redrawn = ImageOps.exif_transpose(picture).convert("RGBA" if has_transparency else "RGB")
        # Chép điểm ảnh sang ảnh trống để không mang theo EXIF và các dữ liệu khác của file gốc
        clean = Image.new(redrawn.mode, redrawn.size)
        clean.paste(redrawn)
        encoded = BytesIO()
        clean.save(encoded, "WEBP", quality=80)
        return PreparedImage(encoded.getvalue(), "image/webp", *clean.size)

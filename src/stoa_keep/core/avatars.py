"""Ảnh đại diện của user, lưu trong database (CORE-11, ADR-0012).

File gửi lên là dữ liệu không đáng tin: tên và kiểu do người gửi tự khai nên không dùng tới. App tự
giải mã, vẽ lại thành ảnh vuông nhỏ rồi mới lưu. File gốc, cùng vị trí chụp ghi trong đó, không được
giữ lại.
"""

import hashlib
from io import BytesIO
from threading import Lock

from PIL import Image, ImageOps
from sqlalchemy import Column, ForeignKey, LargeBinary
from sqlmodel import Field, Session

from stoa_keep.core.db import BigIntegerId, TimestampedModel
from stoa_keep.core.users import User, UserError

# Mỗi lần chỉ giải mã một ảnh, vì máy chủ chỉ có 512 MB cho cả app. Tốn nhất là WebP: thư viện giữ
# vài bản đầy đủ cùng lúc, ảnh 12 triệu điểm cần thêm 190 tới 260 MB (ADR-0012)
_decoding_lock = Lock()


class UserAvatar(TimestampedModel, table=True):
    """Tách khỏi bảng `user` vì bảng đó được đọc ở mọi request, còn ảnh thì trình duyệt đã nhớ."""

    __tablename__ = "user_avatar"

    user_id: int = Field(
        sa_column=Column(
            BigIntegerId,
            ForeignKey("user.id", ondelete="CASCADE"),
            primary_key=True,
            autoincrement=False,
        )
    )
    image: bytes = Field(sa_type=LargeBinary, nullable=False)


class InvalidAvatarError(UserError):
    pass


class AvatarTooLargeError(InvalidAvatarError):
    """Quá nhiều điểm ảnh, dù file có thể rất nhẹ."""


def _draw_square(content: bytes) -> bytes:
    """Giải mã, xoay theo hướng chụp, cắt phần giữa và mã hóa lại thành WebP vuông 384 điểm.

    Ảnh mới được vẽ từ đầu nên không mang theo dữ liệu nào khác của file gốc.
    """
    with Image.open(BytesIO(content), formats=("JPEG", "PNG", "WEBP")) as picture:
        # Vừa đủ cho ảnh 4032 x 3024 của điện thoại khi trình duyệt không cắt trước được
        if picture.width * picture.height > 12_500_000:
            raise AvatarTooLargeError
        # Thu nhỏ trước khi đổi hệ màu, để không phải giữ thêm một bản đầy đủ trong bộ nhớ
        picture.thumbnail((1536, 1536))
        visible = ImageOps.fit(ImageOps.exif_transpose(picture).convert("RGBA"), (384, 384))
    square = Image.new("RGB", visible.size, "#f1ebdc")  # chỗ trong suốt thành màu giấy
    square.paste(visible, mask=visible)
    encoded = BytesIO()
    square.save(encoded, "WEBP", quality=85)
    return encoded.getvalue()


def prepare_avatar(content: bytes) -> bytes:
    """Đổi file người dùng gửi lên thành ảnh sẵn sàng để lưu, hoặc báo `InvalidAvatarError`."""
    if not content:
        raise InvalidAvatarError("Bạn chưa chọn ảnh")
    if len(content) > 8 * 1024 * 1024:
        raise InvalidAvatarError("Ảnh nặng quá, tối đa 8 MB")
    try:
        with _decoding_lock:
            return _draw_square(content)
    except (AvatarTooLargeError, Image.DecompressionBombError) as error:
        raise AvatarTooLargeError(
            "Ảnh quá lớn, tối đa 12,5 triệu điểm ảnh. Hãy thu nhỏ ảnh rồi thử lại"
        ) from error
    except (OSError, SyntaxError, ValueError) as error:  # các lỗi Pillow báo khi file hỏng
        raise InvalidAvatarError(
            "Không đọc được ảnh này. Hãy chọn ảnh JPEG, PNG hoặc WebP"
        ) from error


def set_avatar(session: Session, user: User, content: bytes) -> None:
    """Đặt hoặc thay ảnh đại diện. Ảnh không hợp lệ thì ảnh cũ giữ nguyên."""
    image = prepare_avatar(content)
    session.refresh(user, with_for_update=True)  # hai lần lưu cùng lúc thì lần lượt từng lần
    avatar = session.get(UserAvatar, user.id) or UserAvatar(user_id=user.id, image=image)
    avatar.image = image
    user.avatar_version = hashlib.sha256(image).hexdigest()
    session.add_all([avatar, user])
    session.commit()


def remove_avatar(session: Session, user: User) -> None:
    """Bỏ ảnh, quay về chữ cái đầu. Chưa có ảnh thì không làm gì."""
    session.refresh(user, with_for_update=True)
    avatar = session.get(UserAvatar, user.id)
    if avatar is not None:
        session.delete(avatar)
    user.avatar_version = None
    session.add(user)
    session.commit()


def get_avatar(session: Session, user: User, version: str) -> bytes | None:
    """Ảnh hiện tại của chính user này; `version` của ảnh cũ hoặc của người khác thì trả None."""
    if user.avatar_version is None or user.avatar_version != version:
        return None
    avatar = session.get(UserAvatar, user.id)
    return avatar.image if avatar else None

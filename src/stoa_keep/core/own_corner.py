"""Góc riêng trong hồ sơ: câu tự khắc lên cảnh nền và giờ bắt đầu ngày mới (CORE-17)."""

from sqlmodel import Session

from stoa_keep.core.users import User, UserError


class InvalidInscriptionError(UserError):
    pass


class InvalidDayStartHourError(UserError):
    pass


def save_own_corner(session: Session, user: User, inscription: str, day_start_hour: int) -> None:
    """Câu để trống thì về lời chào của chủ đề. Đổi giờ chỉ đổi cách tính "hôm nay" từ lúc này,
    ngày của những gì đã ghi giữ nguyên (ADR-0006)."""
    inscription = " ".join(inscription.replace("\0", " ").split())
    if len(inscription) > 24:  # bằng lời chào dài nhất của chủ đề, vừa thanh xà trên điện thoại
        raise InvalidInscriptionError(f"Câu này dài {len(inscription)} ký tự, tối đa 24 ký tự")
    if not 0 <= day_start_hour <= 23:
        raise InvalidDayStartHourError("Giờ bắt đầu ngày phải từ 0 đến 23")
    user.own_inscription = inscription or None
    user.day_start_hour = day_start_hour
    session.add(user)
    session.commit()

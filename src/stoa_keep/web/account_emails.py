"""Thư về tài khoản: mã xác minh email, mã đặt lại mật khẩu và thư chào mừng.

Mỗi thư có bản HTML và bản chữ thường trong `templates/emails/`.
"""

import logging

from stoa_keep.core.email import Email, EmailDeliveryError, send_email
from stoa_keep.web.templating import templates

logger = logging.getLogger(__name__)


def _compose(recipient: str, subject: str, template_name: str, **values: str) -> Email:
    return Email(
        recipient=recipient,
        subject=subject,
        html=templates.env.get_template(f"emails/{template_name}.html").render(values),
        text=templates.env.get_template(f"emails/{template_name}.txt").render(values),
    )


def verification_email(recipient: str, code: str) -> Email:
    return _compose(recipient, f"{code} là mã xác minh Stoa Keep", "verification", code=code)


def email_verification_email(recipient: str, code: str) -> Email:
    """Cho tài khoản có từ trước; đăng ký mới thì dùng `verification_email`."""
    return _compose(recipient, "Xác minh email của bạn ở Stoa Keep", "verify_email", code=code)


def send_password_reset_email(recipient: str, code: str) -> None:
    """Không gửi được thì chỉ ghi log: báo cho người đang chờ là để lộ email này có tài khoản."""
    # Mã không nằm ở tiêu đề, vì điện thoại hiện tiêu đề thư cả khi đang khóa màn hình
    email = _compose(recipient, "Đặt lại mật khẩu Stoa Keep", "password_reset", code=code)
    try:
        send_email(email)
    except EmailDeliveryError:
        logger.warning("Không gửi được thư đặt lại mật khẩu")


def send_welcome_email(recipient: str, app_url: str) -> None:
    """Tài khoản đã tạo xong rồi, nên thư này không gửi được thì chỉ ghi log."""
    email = _compose(recipient, "Chào mừng bạn đến với Stoa Keep", "welcome", app_url=app_url)
    try:
        send_email(email)
    except EmailDeliveryError:
        logger.warning("Không gửi được thư chào mừng")

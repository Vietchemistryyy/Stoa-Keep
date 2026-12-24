"""Gửi thư cho người dùng qua API của Brevo (ADR-0019).

Dùng HTTPS thay cho SMTP vì Render Free chặn cổng SMTP. Mọi loại thư đều đi qua `send_email`; nội
dung thư do nơi gọi soạn, ví dụ `web/account_emails.py`.
"""

import logging
from dataclasses import dataclass

import httpx2

from stoa_keep.core.config import get_settings

logger = logging.getLogger(__name__)


@dataclass(frozen=True)
class Email:
    recipient: str
    subject: str
    html: str
    text: str


class EmailDeliveryError(Exception):
    """Dịch vụ gửi thư không nhận thư, hoặc không liên lạc được."""


def send_email(email: Email) -> None:
    """Giao thư cho Brevo. Không lỗi nghĩa là Brevo đã nhận, chưa chắc thư đã tới hộp thư."""
    settings = get_settings()
    if not settings.email_api_key:
        raise EmailDeliveryError("Chưa cấu hình gửi thư")
    try:
        response = httpx2.post(
            "https://api.brevo.com/v3/smtp/email",
            headers={"api-key": settings.email_api_key.get_secret_value()},
            json={
                "sender": {"name": settings.app_name, "email": settings.email_sender_address},
                "to": [{"email": email.recipient}],
                "subject": email.subject,
                "htmlContent": email.html,
                "textContent": email.text,
            },
            timeout=10,
        )
        response.raise_for_status()
    except httpx2.HTTPStatusError as error:
        # Chỉ ghi mã lỗi: phần trả lời của Brevo có thể chép lại email người nhận
        logger.error("Brevo từ chối thư, mã %s", error.response.status_code)
        raise EmailDeliveryError("Dịch vụ gửi thư từ chối") from error
    except httpx2.HTTPError as error:
        logger.error("Không liên lạc được Brevo: %s", type(error).__name__)
        raise EmailDeliveryError("Không liên lạc được dịch vụ gửi thư") from error

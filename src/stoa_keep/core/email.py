"""Gửi thư cho người dùng qua API của Brevo (ADR-0019).

Dùng HTTPS thay cho SMTP vì Render Free chặn cổng SMTP. Mọi loại thư đều đi qua `send_email`; nội
dung thư do nơi gọi soạn, ví dụ `web/account_emails.py`.
"""

import logging
import re
from dataclasses import dataclass

import httpx2
from pydantic import BaseModel, ValidationError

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


class _BrevoRefusal(BaseModel):
    code: str = ""
    message: str = ""


def _refusal_reason(response: httpx2.Response) -> str:
    """Lý do Brevo từ chối, để ghi log. Che mọi email và khóa, vì Brevo có thể chép lại chúng."""
    try:
        refusal = _BrevoRefusal.model_validate_json(response.content)
    except ValidationError:
        return "không rõ lý do"
    reason = " ".join(f"{refusal.code}: {refusal.message}".split())
    reason = re.sub(r"\S*@\S*", "[email]", reason)
    return re.sub(r"\S*x(?:keysib|smtpsib)-\S*", "[khóa]", reason)[:300]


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
        logger.error(
            "Brevo từ chối thư, mã %s, %s",
            error.response.status_code,
            _refusal_reason(error.response),
        )
        raise EmailDeliveryError("Dịch vụ gửi thư từ chối") from error
    except httpx2.HTTPError as error:
        logger.error("Không liên lạc được Brevo: %s", type(error).__name__)
        raise EmailDeliveryError("Không liên lạc được dịch vụ gửi thư") from error

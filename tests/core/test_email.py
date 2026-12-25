import logging

import httpx2
import pytest

from stoa_keep.core.config import get_settings
from stoa_keep.core.email import Email, EmailDeliveryError, send_email

EMAIL = Email("viet@example.com", "Chào bạn", "<p>Chào bạn</p>", "Chào bạn")


@pytest.fixture
def email_settings(monkeypatch):
    monkeypatch.setenv("STOA_EMAIL_API_KEY", "khoa-gui-thu-trong-test")
    monkeypatch.setenv("STOA_EMAIL_SENDER_ADDRESS", "sender@example.com")
    get_settings.cache_clear()


def answer_with(monkeypatch, answer):
    """Thay lời gọi mạng: `answer` nhận request và trả về response, hoặc ném lỗi."""
    transport = httpx2.MockTransport(answer)

    def post(url, **options):
        with httpx2.Client(transport=transport) as client:
            return client.post(url, **options)

    monkeypatch.setattr(httpx2, "post", post)


def test_email_is_handed_to_brevo(email_settings, monkeypatch):
    requests = []

    def accept(request):
        requests.append(request)
        return httpx2.Response(201, json={"messageId": "1"})

    answer_with(monkeypatch, accept)
    send_email(EMAIL)

    request = requests[0]
    assert str(request.url) == "https://api.brevo.com/v3/smtp/email"
    assert request.headers["api-key"] == "khoa-gui-thu-trong-test"
    body = request.read().decode()
    for value in ("viet@example.com", "sender@example.com", "<p>Chào bạn</p>"):
        assert value in body


def test_log_says_why_brevo_refused_without_private_data(email_settings, monkeypatch, caplog):
    message = "Not allowed for <viet@example.com>\nwith key xkeysib-0123abc-XyZ"
    answer_with(
        monkeypatch,
        lambda request: httpx2.Response(
            403, json={"code": "permission_denied", "message": message}
        ),
    )
    with caplog.at_level(logging.INFO), pytest.raises(EmailDeliveryError):
        send_email(EMAIL)
    assert "mã 403, permission_denied: Not allowed for [email] with key [khóa]" in caplog.text


@pytest.mark.parametrize("body", [b"<html>Forbidden</html>", b"", b'["x"]', b'{"code": null}'])
def test_unreadable_refusal_is_still_a_delivery_error(email_settings, monkeypatch, caplog, body):
    answer_with(monkeypatch, lambda request: httpx2.Response(403, content=body))
    with pytest.raises(EmailDeliveryError):
        send_email(EMAIL)
    assert "mã 403, không rõ lý do" in caplog.text


def test_unreachable_service_raises_delivery_error(email_settings, monkeypatch):
    def fail(request):
        raise httpx2.ConnectTimeout("timeout", request=request)

    answer_with(monkeypatch, fail)
    with pytest.raises(EmailDeliveryError):
        send_email(EMAIL)


def test_sending_without_configuration_raises_delivery_error():
    with pytest.raises(EmailDeliveryError):
        send_email(EMAIL)

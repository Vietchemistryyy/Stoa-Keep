import base64
import json
from datetime import UTC, datetime, timedelta

import http_ece
import httpx2
import pytest
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import encode_dss_signature
from sqlmodel import select

from stoa_keep.core import push
from stoa_keep.core.clock import utc_now
from stoa_keep.core.push import (
    InvalidPushDeviceError,
    PushDevice,
    PushMessage,
    is_push_paused,
    pause_push,
    push_paused_until,
    push_public_key,
    quiet_end,
    remove_push_device,
    save_push_device,
    send_push,
    send_test_push,
)
from stoa_keep.core.sessions import create_session, delete_session

MESSAGE = PushMessage("group-1", "Nhà mình", "Bình: Tối nay ăn gì?", "/groups/1")
ENDPOINT = "https://fcm.googleapis.com/fcm/send/thiet-bi"
AUTH_SECRET = base64.urlsafe_b64encode(bytes(range(16))).rstrip(b"=").decode()


def decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@pytest.fixture
def browser_key():
    return ec.generate_private_key(ec.SECP256R1())


@pytest.fixture
def public_key(browser_key) -> str:
    point = browser_key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )
    return base64.urlsafe_b64encode(point).rstrip(b"=").decode()


@pytest.fixture
def push_service(monkeypatch):
    """Dịch vụ thông báo giả: ghi lại mọi request và trả về `status`."""

    class PushService:
        status = 201
        requests: list[httpx2.Request] = []

        def answer(self, request):
            self.requests.append(request)
            return httpx2.Response(self.status)

    service = PushService()
    service.requests = []
    real_client = httpx2.Client
    monkeypatch.setattr(
        push.httpx2,
        "Client",
        lambda **options: real_client(transport=httpx2.MockTransport(service.answer), **options),
    )
    return service


def count_devices(session) -> int:
    session.expire_all()
    return len(session.exec(select(PushDevice)).all())


def test_browser_can_read_and_verify_the_notification(
    db_session, make_user, push_service, browser_key, public_key
):
    user = make_user()
    save_push_device(
        db_session, create_session(db_session, user), ENDPOINT, public_key, AUTH_SECRET
    )
    send_push([user.id], MESSAGE)

    [request] = push_service.requests
    assert str(request.url) == ENDPOINT
    assert "Tối nay" not in str(request.content)
    content = http_ece.decrypt(
        request.content,
        private_key=browser_key,
        auth_secret=decode(AUTH_SECRET),
        version="aes128gcm",
    )
    assert json.loads(content) == {
        "key": "group-1",
        "title": "Nhà mình",
        "body": "Bình: Tối nay ăn gì?",
        "path": "/groups/1",
        "isOnBell": True,
        "playsSound": True,
    }

    token = request.headers["Authorization"].removeprefix("vapid t=").partition(",")[0]
    unsigned, _, signature = token.rpartition(".")
    number = decode(signature)
    app_key = ec.EllipticCurvePublicKey.from_encoded_point(
        ec.SECP256R1(), decode(push_public_key())
    )
    app_key.verify(  # ném lỗi khi chữ ký sai
        encode_dss_signature(int.from_bytes(number[:32]), int.from_bytes(number[32:])),
        unsigned.encode(),
        ec.ECDSA(hashes.SHA256()),
    )
    assert json.loads(decode(unsigned.partition(".")[2]))["aud"] == "https://fcm.googleapis.com"


@pytest.mark.parametrize(
    "endpoint",
    [
        "http://fcm.googleapis.com/fcm/send/1",
        "https://169.254.169.254/latest/meta-data",
        "https://fcm.googleapis.com.example.com/1",
        "https://fcm.googleapis.com@example.com/1",
        "https://fcm.googleapis.com:8443/1",
        "https://fcm.googleapis.com/" + "a" * 2000,
    ],
)
def test_server_only_calls_known_push_services(db_session, make_user, public_key, endpoint):
    token = create_session(db_session, make_user())
    with pytest.raises(InvalidPushDeviceError):
        save_push_device(db_session, token, endpoint, public_key, AUTH_SECRET)


@pytest.mark.parametrize("bad_key", ["", "khong-phai-khoa", "é"])
def test_unusable_browser_keys_are_refused(db_session, make_user, public_key, bad_key):
    token = create_session(db_session, make_user())
    with pytest.raises(InvalidPushDeviceError):
        save_push_device(db_session, token, ENDPOINT, bad_key, AUTH_SECRET)
    with pytest.raises(InvalidPushDeviceError):
        save_push_device(db_session, token, ENDPOINT, public_key, bad_key)


def test_browser_follows_whoever_is_logged_in(db_session, make_user, push_service, public_key):
    first, second = make_user("first@example.com"), make_user("second@example.com")
    first_token = create_session(db_session, first)
    save_push_device(db_session, first_token, ENDPOINT, public_key, AUTH_SECRET)
    second_token = create_session(db_session, second)
    save_push_device(db_session, second_token, ENDPOINT, public_key, AUTH_SECRET)
    send_push([first.id], MESSAGE)
    assert push_service.requests == []

    delete_session(db_session, second_token)  # đăng xuất
    assert count_devices(db_session) == 0


def test_expired_session_gets_nothing(db_session, make_user, push_service, public_key):
    user = make_user()
    token = create_session(db_session, user, now=utc_now() - timedelta(days=400))
    save_push_device(db_session, token, ENDPOINT, public_key, AUTH_SECRET)
    send_push([user.id], MESSAGE)
    assert push_service.requests == []


@pytest.mark.parametrize(("status", "devices_left"), [(410, 0), (404, 0), (429, 1), (500, 1)])
def test_only_unsubscribed_devices_are_forgotten(
    db_session, make_user, push_service, public_key, caplog, status, devices_left
):
    user = make_user()
    save_push_device(
        db_session, create_session(db_session, user), ENDPOINT, public_key, AUTH_SECRET
    )
    push_service.status = status
    send_push([user.id], MESSAGE)
    assert count_devices(db_session) == devices_left
    assert "thiet-bi" not in caplog.text


@pytest.mark.parametrize(
    ("status", "delivery"),
    [(201, "accepted"), (406, "throttled"), (429, "throttled"), (403, "refused"), (410, "gone")],
)
def test_test_push_tells_what_the_service_answered(
    db_session, make_user, push_service, public_key, status, delivery
):
    token = create_session(db_session, make_user())
    assert send_test_push(db_session, token, MESSAGE) == "unregistered"
    save_push_device(db_session, token, ENDPOINT, public_key, AUTH_SECRET)
    push_service.status = status
    assert send_test_push(db_session, token, MESSAGE) == delivery
    assert count_devices(db_session) == (0 if delivery == "gone" else 1)


def test_test_push_goes_only_to_the_browser_that_asked(
    db_session, make_user, push_service, public_key
):
    user = make_user()
    here, elsewhere = create_session(db_session, user), create_session(db_session, user)
    save_push_device(db_session, here, ENDPOINT, public_key, AUTH_SECRET)
    save_push_device(db_session, elsewhere, f"{ENDPOINT}-2", public_key, AUTH_SECRET)
    send_test_push(db_session, here, MESSAGE)
    assert [str(request.url) for request in push_service.requests] == [ENDPOINT]


@pytest.mark.parametrize(
    "endpoint",
    [
        "https://web.push.apple.com/thiet-bi",
        "https://api.push.apple.com/thiet-bi",
        "https://wns2-sg2p.notify.windows.com/w/?token=thiet-bi",
    ],
)
def test_push_services_with_many_hosts_are_accepted(db_session, make_user, public_key, endpoint):
    token = create_session(db_session, make_user())
    save_push_device(db_session, token, endpoint, public_key, AUTH_SECRET)
    assert count_devices(db_session) == 1


def test_unknown_service_is_logged_without_the_device_address(
    db_session, make_user, public_key, caplog
):
    token = create_session(db_session, make_user())
    with pytest.raises(InvalidPushDeviceError):
        save_push_device(
            db_session, token, "https://push.example.com/thiet-bi", public_key, AUTH_SECRET
        )
    assert "push.example.com" in caplog.text
    assert "thiet-bi" not in caplog.text


def test_unreachable_service_does_not_fail(
    db_session, make_user, push_service, public_key, monkeypatch
):
    user = make_user()
    save_push_device(
        db_session, create_session(db_session, user), ENDPOINT, public_key, AUTH_SECRET
    )

    def refuse(request):
        raise httpx2.ConnectError("mất mạng", request=request)

    monkeypatch.setattr(push_service, "answer", refuse)
    send_push([user.id], MESSAGE)
    assert count_devices(db_session) == 1


def test_turning_off_affects_only_this_browser(db_session, make_user, public_key):
    user = make_user()
    laptop, phone = create_session(db_session, user), create_session(db_session, user)
    save_push_device(db_session, laptop, ENDPOINT, public_key, AUTH_SECRET)
    save_push_device(db_session, phone, f"{ENDPOINT}-2", public_key, AUTH_SECRET)
    remove_push_device(db_session, laptop)
    [device] = db_session.exec(select(PushDevice)).all()
    assert device.endpoint == f"{ENDPOINT}-2"


def test_paused_user_gets_nothing_until_the_pause_ends(
    db_session, make_user, push_service, public_key
):
    user = make_user()
    token = create_session(db_session, user)
    save_push_device(db_session, token, ENDPOINT, public_key, AUTH_SECRET)
    pause_push(db_session, user, "hour")
    send_push([user.id], MESSAGE)
    assert push_service.requests == []
    assert send_test_push(db_session, token, MESSAGE) == "accepted"  # nút "Gửi thử"
    assert len(push_service.requests) == 1

    pause_push(db_session, user, "hour", now=utc_now() - timedelta(hours=2))  # đã hết giờ
    assert push_paused_until(user) is None
    send_push([user.id], MESSAGE)
    pause_push(db_session, user, "none")
    send_push([user.id], MESSAGE)
    assert len(push_service.requests) == 3


@pytest.mark.parametrize(
    ("now_hour_utc", "expected_day"),
    [(15, 25), (18, 25), (1, 25), (0, 24)],  # 22h, 1h sáng hôm sau, 8h, 7h ở Việt Nam
)
def test_pause_until_morning_ends_at_the_next_eight_oclock(
    db_session, make_user, now_hour_utc, expected_day
):
    user = make_user()
    now = datetime(2026, 12, 24, now_hour_utc, tzinfo=UTC)
    pause_push(db_session, user, "morning", now=now)
    until = push_paused_until(user, now=now)
    assert (until.day, until.hour, until.minute) == (expected_day, 8, 0)


@pytest.mark.parametrize(
    ("duration", "expected_length"),
    [
        ("quarter_hour", timedelta(minutes=15)),
        ("hour", timedelta(hours=1)),
        ("eight_hours", timedelta(hours=8)),
        ("day", timedelta(hours=24)),
    ],
)
def test_pause_lasts_as_long_as_chosen(duration, expected_length):
    now = datetime(2026, 12, 24, 15, tzinfo=UTC)
    assert quiet_end(duration, "Asia/Ho_Chi_Minh", now) == now + expected_length


def test_pause_without_an_end_lasts_until_it_is_lifted(
    db_session, make_user, push_service, public_key
):
    user = make_user()
    token = create_session(db_session, user)
    save_push_device(db_session, token, ENDPOINT, public_key, AUTH_SECRET)
    pause_push(db_session, user, "forever", now=utc_now() - timedelta(days=400))
    send_push([user.id], MESSAGE)
    assert push_service.requests == []
    assert is_push_paused(user)
    pause_push(db_session, user, "none")
    send_push([user.id], MESSAGE)
    assert len(push_service.requests) == 1


@pytest.mark.parametrize(("shows_preview", "body"), [(None, "Có tin nhắn mới"), (True, "Bí mật")])
def test_text_stays_out_of_the_push_until_the_user_asks_for_it(
    db_session, make_user, push_service, public_key, browser_key, shows_preview, body
):
    user = make_user()
    if shows_preview is not None:
        user.shows_message_preview = shows_preview
    token = create_session(db_session, user)
    save_push_device(db_session, token, ENDPOINT, public_key, AUTH_SECRET)
    send_push(
        [user.id],
        PushMessage("group-1", "Nhà mình", "Bí mật", "/groups/1", discreet_body="Có tin nhắn mới"),
    )
    content = http_ece.decrypt(
        push_service.requests[0].content,
        private_key=browser_key,
        auth_secret=decode(AUTH_SECRET),
        version="aes128gcm",
    )
    assert json.loads(content)["body"] == body

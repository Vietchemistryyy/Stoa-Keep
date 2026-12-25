"""Gửi thông báo tới trình duyệt bằng Web Push, kể cả khi trang đã đóng (ADR-0027).

Trình duyệt của mỗi hãng có một dịch vụ nhận tin. App mã hóa nội dung bằng khóa của thiết bị rồi
giao cho dịch vụ đó, nên dịch vụ không đọc được. Nhờ vậy không trang nào phải hỏi máy chủ liên tục.
"""

import base64
import binascii
import json
import logging
from collections.abc import Sequence
from dataclasses import dataclass
from datetime import UTC, datetime, timedelta
from functools import lru_cache
from typing import Literal
from urllib.parse import urlsplit

import http_ece
import httpx2
from cryptography.hazmat.primitives import hashes, serialization
from cryptography.hazmat.primitives.asymmetric import ec
from cryptography.hazmat.primitives.asymmetric.utils import decode_dss_signature
from cryptography.hazmat.primitives.kdf.hkdf import HKDF
from sqlalchemy import Index, Text, UniqueConstraint, and_
from sqlmodel import Field, Session, col, delete, or_, select

from stoa_keep.core.clock import as_utc, to_local, utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.db import BigIntegerId, TimestampedModel, get_engine, id_field, user_id_field
from stoa_keep.core.sessions import UserSession, hash_token
from stoa_keep.core.users import User

logger = logging.getLogger(__name__)

# Dịch vụ của trình duyệt trả lời thế nào; "gone" là trình duyệt đã hủy đăng ký
type Delivery = Literal["accepted", "gone", "throttled", "refused", "unreachable"]

# Các mốc tắt thông báo, dùng cho cả tạm im trên mọi máy và tắt riêng một cuộc trò chuyện
type QuietDuration = Literal[
    "none", "quarter_hour", "hour", "eight_hours", "day", "morning", "forever"
]


class PushDevice(TimestampedModel, table=True):
    """Một trình duyệt đã cho phép nhận thông báo.

    Gắn với phiên đăng nhập: đăng xuất, đổi mật khẩu hay bị khóa là phiên mất, thiết bị mất theo,
    nên người dùng máy đó sau này không thấy tin của tài khoản cũ.
    """

    __tablename__ = "push_device"
    __table_args__ = (
        UniqueConstraint("session_id", name="push_device_session_id_key"),
        UniqueConstraint("endpoint", name="push_device_endpoint_key"),
        Index("push_device_user_id_idx", "user_id"),
    )

    id: int = id_field()
    user_id: int = user_id_field()
    session_id: int = Field(
        foreign_key="user_session.id", ondelete="CASCADE", nullable=False, sa_type=BigIntegerId
    )
    endpoint: str = Field(sa_type=Text, nullable=False)
    public_key: str = Field(max_length=100, nullable=False)
    auth_secret: str = Field(max_length=40, nullable=False)


@dataclass(frozen=True)
class PushMessage:
    """Thông báo mới cùng `key` thay thông báo cũ.

    `is_on_bell`: `key` trùng một `Notification.key`, nên thông báo tự đóng khi mục đó không còn
    trên chuông. Không có trên chuông thì đóng khi người dùng mở `path`. `discreet_body` thay cho
    `body` với người không chọn hiện nội dung.
    """

    key: str
    title: str
    body: str
    path: str
    discreet_body: str | None = None
    is_on_bell: bool = True


class InvalidPushDeviceError(ValueError):
    """Trình duyệt gửi lên địa chỉ hoặc khóa không dùng được."""


# ---------- Khóa của app ----------


def _encode(content: bytes) -> str:
    return base64.urlsafe_b64encode(content).rstrip(b"=").decode()


def _decode(text: str) -> bytes:
    return base64.urlsafe_b64decode(text + "=" * (-len(text) % 4))


@lru_cache
def _signing_key(secret_key: str) -> ec.EllipticCurvePrivateKey:
    """Suy từ `STOA_SECRET_KEY` để không phải đặt thêm khóa. Đổi khóa đó thì trình duyệt tự đăng ký
    lại ở lần mở trang sau."""
    seed = HKDF(hashes.SHA256(), length=48, salt=None, info=b"stoa-keep web push").derive(
        secret_key.encode()
    )
    return ec.derive_private_key(
        int.from_bytes(seed) % (ec.SECP256R1().group_order - 1) + 1, ec.SECP256R1()
    )


def _app_key() -> ec.EllipticCurvePrivateKey:
    return _signing_key(get_settings().secret_key.get_secret_value())


def _public_bytes(key: ec.EllipticCurvePrivateKey) -> bytes:
    return key.public_key().public_bytes(
        serialization.Encoding.X962, serialization.PublicFormat.UncompressedPoint
    )


def push_public_key() -> str:
    """Trình duyệt cần khóa này để chỉ nhận thông báo do app gửi."""
    return _encode(_public_bytes(_app_key()))


def _authorization(endpoint: str) -> str:
    """Chữ ký VAPID (RFC 8292) chứng minh thông báo do app này gửi."""
    address = urlsplit(endpoint)
    claims = {
        "aud": f"{address.scheme}://{address.netloc}",
        "exp": int((utc_now() + timedelta(hours=12)).timestamp()),
        "sub": f"https://{get_settings().allowed_hosts[0].replace('*', 'localhost')}",
    }
    parts = ({"typ": "JWT", "alg": "ES256"}, claims)
    unsigned = ".".join(_encode(json.dumps(part).encode()) for part in parts)
    signature = decode_dss_signature(_app_key().sign(unsigned.encode(), ec.ECDSA(hashes.SHA256())))
    token = f"{unsigned}.{_encode(b''.join(number.to_bytes(32) for number in signature))}"
    return f"vapid t={token}, k={push_public_key()}"


# ---------- Thiết bị ----------


def _is_push_service(endpoint: str) -> bool:
    """Chỉ gửi tới dịch vụ của các hãng trình duyệt, để không ai bắt máy chủ gọi địa chỉ tùy ý."""
    address = urlsplit(endpoint)
    host = address.netloc
    return address.scheme == "https" and (
        host
        in {
            "fcm.googleapis.com",  # Chrome, Edge trên Android, Opera, Samsung
            "jmt17.google.com",  # một số bản Chrome và Brave
            "updates.push.services.mozilla.com",  # Firefox
        }
        or host.endswith((".notify.windows.com", ".push.apple.com"))  # Edge trên Windows, Safari
    )


def save_push_device(
    session: Session, token: str, endpoint: str, public_key: str, auth_secret: str
) -> None:
    """Ghi thiết bị cho phiên đang đăng nhập, thay thiết bị cũ của phiên hoặc trình duyệt này."""
    try:
        ec.EllipticCurvePublicKey.from_encoded_point(ec.SECP256R1(), _decode(public_key))
        has_valid_keys = len(_decode(auth_secret)) == 16
    except (ValueError, binascii.Error) as error:
        raise InvalidPushDeviceError("Khóa của trình duyệt không hợp lệ") from error
    if not _is_push_service(endpoint):
        # Chỉ ghi tên miền, để biết còn thiếu trình duyệt nào mà không lộ địa chỉ của thiết bị
        logger.warning("Dịch vụ thông báo chưa được hỗ trợ: %r", urlsplit(endpoint).hostname)
        raise InvalidPushDeviceError("Trình duyệt này dùng dịch vụ thông báo chưa được hỗ trợ")
    if not has_valid_keys or len(endpoint) > 2000:
        raise InvalidPushDeviceError("Trình duyệt gửi lên khóa hoặc địa chỉ không hợp lệ")
    user_session = session.exec(
        select(UserSession).where(UserSession.token_hash == hash_token(token))
    ).one()
    session.exec(
        delete(PushDevice).where(
            or_(col(PushDevice.session_id) == user_session.id, col(PushDevice.endpoint) == endpoint)
        )
    )
    session.add(
        PushDevice(
            user_id=user_session.user_id,
            session_id=user_session.id,
            endpoint=endpoint,
            public_key=public_key,
            auth_secret=auth_secret,
        )
    )
    session.commit()


def remove_push_device(session: Session, token: str) -> None:
    session.exec(
        delete(PushDevice).where(
            col(PushDevice.session_id).in_(
                select(UserSession.id).where(UserSession.token_hash == hash_token(token))
            )
        )
    )
    session.commit()


# ---------- Tạm im ----------


def quiet_end(duration: QuietDuration, timezone: str, now: datetime) -> datetime | None:
    """Lúc thông báo tự có lại. None là không có giờ hết: không tắt, hoặc tắt tới khi tự bật lại."""
    match duration:
        case "none" | "forever":
            return None
        case "quarter_hour":
            return now + timedelta(minutes=15)
        case "hour":
            return now + timedelta(hours=1)
        case "eight_hours":
            return now + timedelta(hours=8)
        case "day":
            return now + timedelta(days=1)
        case "morning":  # 8 giờ sáng gần nhất theo giờ của user
            local_now = to_local(now, timezone)
            morning = local_now.replace(hour=8, minute=0, second=0, microsecond=0)
            if morning <= local_now:
                morning += timedelta(days=1)
            return morning.astimezone(UTC)


def pause_push(
    session: Session, user: User, duration: QuietDuration, now: datetime | None = None
) -> None:
    """Tạm im trên mọi máy của user; "none" là bật lại ngay."""
    user.is_push_paused_indefinitely = duration == "forever"
    user.push_paused_until = quiet_end(duration, user.timezone, now or utc_now())
    session.add(user)
    session.commit()


def push_paused_until(user: User, now: datetime | None = None) -> datetime | None:
    """Giờ hết tạm im theo múi giờ của user; None là không tạm im, hoặc im tới khi tự bật lại."""
    if user.push_paused_until is None or as_utc(user.push_paused_until) <= (now or utc_now()):
        return None
    return to_local(as_utc(user.push_paused_until), user.timezone)


def is_push_paused(user: User) -> bool:
    return user.is_push_paused_indefinitely or push_paused_until(user) is not None


# ---------- Gửi ----------


def _deliver(client: httpx2.Client, device: PushDevice, topic: str, content: str) -> Delivery:
    encrypted = http_ece.encrypt(
        content.encode(),
        private_key=ec.generate_private_key(ec.SECP256R1()),
        dh=_decode(device.public_key),
        auth_secret=_decode(device.auth_secret),
        version="aes128gcm",
    )
    try:
        response = client.post(
            device.endpoint,
            content=encrypted,
            headers={
                "Authorization": _authorization(device.endpoint),
                "Content-Encoding": "aes128gcm",
                "Content-Type": "application/octet-stream",
                "TTL": "86400",  # máy đang tắt thì giữ tối đa một ngày
                "Urgency": "high",
                "Topic": topic,  # máy bật lại chỉ nhận tin cuối của mỗi cuộc trò chuyện
            },
        )
    except httpx2.HTTPError as error:
        logger.warning("Không gửi được thông báo: %s", type(error).__name__)
        return "unreachable"
    if response.status_code in {404, 410}:
        return "gone"
    if response.is_error:
        # Không ghi địa chỉ của thiết bị: ai có nó cũng gửi rác tới được
        logger.warning(
            "Dịch vụ thông báo %s từ chối, mã %s",
            urlsplit(device.endpoint).hostname,
            response.status_code,
        )
        # Edge trả 406 thay cho 429 khi một máy nhận quá nhiều thông báo
        return "throttled" if response.status_code in {406, 429} else "refused"
    return "accepted"


def body_for(message: PushMessage, user: User) -> str:
    """Chỉ người đã chọn hiện nội dung mới thấy `body`, những người khác thấy `discreet_body`."""
    if message.discreet_body is not None and not user.shows_message_preview:
        return message.discreet_body
    return message.body


def _payload(message: PushMessage, user: User) -> str:
    return json.dumps(
        {
            "key": message.key,
            "title": message.title,
            "body": body_for(message, user),
            "path": message.path,
            "isOnBell": message.is_on_bell,
            "playsSound": user.plays_notification_sound,
        }
    )


def send_push(user_ids: Sequence[int], message: PushMessage) -> None:
    """Gửi tới mọi thiết bị của những người này. Chạy sau khi đã trả lời request (BackgroundTasks),
    và không giữ kết nối database trong lúc gọi mạng."""
    with Session(get_engine()) as session:
        now = utc_now()
        is_listening = and_(
            col(User.is_push_paused_indefinitely).is_(False),
            or_(col(User.push_paused_until).is_(None), col(User.push_paused_until) <= now),
        )
        devices = session.exec(
            select(PushDevice, User)
            .join(UserSession, col(UserSession.id) == col(PushDevice.session_id))
            .join(User, col(User.id) == col(PushDevice.user_id))
            .where(
                col(PushDevice.user_id).in_(user_ids),
                col(UserSession.expires_at) > now,
                is_listening,
            )
        ).all()
    if not devices:
        return
    with httpx2.Client(timeout=5) as client:
        gone_ids = [
            device.id
            for device, user in devices
            if _deliver(client, device, message.key, _payload(message, user)) == "gone"
        ]
    if gone_ids:
        with Session(get_engine()) as session:
            session.exec(delete(PushDevice).where(col(PushDevice.id).in_(gone_ids)))
            session.commit()


def send_test_push(
    session: Session, token: str, message: PushMessage
) -> Delivery | Literal["unregistered"]:
    """Gửi ngay tới riêng trình duyệt đang đăng nhập và cho biết kết quả, để người dùng thấy vì sao
    máy mình không nhận được. "unregistered" là máy chủ không có trình duyệt này."""
    registered = session.exec(
        select(PushDevice, User)
        .join(UserSession, col(UserSession.id) == col(PushDevice.session_id))
        .join(User, col(User.id) == col(PushDevice.user_id))
        .where(UserSession.token_hash == hash_token(token))
    ).first()
    if registered is None:
        return "unregistered"
    device, user = registered
    with httpx2.Client(timeout=5) as client:
        delivery = _deliver(client, device, message.key, _payload(message, user))
    if delivery == "gone":
        session.delete(device)
        session.commit()
    return delivery

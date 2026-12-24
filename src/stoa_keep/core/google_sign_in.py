"""Đăng nhập bằng tài khoản Google theo OpenID Connect (CORE-20, ADR-0033).

1. `start_google_sign_in` tạo địa chỉ trang đăng nhập của Google và phần cần nhớ trong cookie.
2. Google đưa người dùng quay lại kèm một mã. `fetch_google_identity` đổi mã đó lấy danh tính.
3. `sign_in_with_google` tìm hoặc tạo tài khoản. Email trùng mà chưa chắc cùng một người thì cần mật
   khẩu trước, rồi mới tới `link_google_account`.
"""

import base64
import binascii
import hashlib
import hmac
import logging
import secrets
from datetime import datetime
from urllib.parse import urlencode

import httpx2
from cryptography.fernet import Fernet, InvalidToken
from pydantic import BaseModel, Field, ValidationError
from sqlmodel import Session, select

from stoa_keep.core.clock import utc_now
from stoa_keep.core.config import get_settings
from stoa_keep.core.users import (
    AccountLockedError,
    User,
    UserError,
    create_user_with_password_hash,
    get_user_by_email,
    normalize_email,
    validate_email,
)

logger = logging.getLogger(__name__)


class GoogleSignInAttempt(BaseModel):
    """Phần trình duyệt giữ trong lúc người dùng ở trang của Google."""

    state: str
    nonce: str
    code_verifier: str
    next_path: str


class GoogleIdentity(BaseModel):
    """Người mà Google vừa xác nhận. `subject` là mã cố định, còn email có thể đổi chủ."""

    subject: str
    email: str
    # Google chính là nơi quản lý hộp thư này, nên email chắc chắn đang thuộc về người đăng nhập
    is_mailbox_owner: bool


class GoogleSignInError(UserError):
    """Không đăng nhập bằng Google được; thông báo viết cho người dùng đọc."""


class SignupClosedError(GoogleSignInError):
    pass


class PasswordRequiredError(GoogleSignInError):
    """Email đã có tài khoản, nhưng chưa chắc tài khoản đó là của người đang đăng nhập."""


# ---------- Cookie mã hóa ----------
def _cookie_cipher(purpose: str) -> Fernet:
    """Mỗi loại dữ liệu một khóa, để cookie loại này không dùng thay cho loại kia được."""
    secret_key = get_settings().secret_key.get_secret_value().encode()
    key = hmac.digest(secret_key, f"google-sign-in:{purpose}".encode(), "sha256")
    return Fernet(base64.urlsafe_b64encode(key))


def seal(content: BaseModel) -> str:
    """Mã hóa và ký, để trình duyệt giữ hộ mà không đọc hay sửa được."""
    return (
        _cookie_cipher(type(content).__name__).encrypt(content.model_dump_json().encode()).decode()
    )


def unseal[Content: BaseModel](content_type: type[Content], sealed: str | None) -> Content | None:
    """Mở nội dung đã `seal`; không có, bị sửa hoặc quá 10 phút thì trả None."""
    if not sealed:
        return None
    try:
        content = _cookie_cipher(content_type.__name__).decrypt(sealed.encode(), ttl=600)
    except InvalidToken:
        return None
    return content_type.model_validate_json(content)


# ---------- Nói chuyện với Google ----------
class _TokenResponse(BaseModel):
    id_token: str


class _IdTokenClaims(BaseModel):
    iss: str
    aud: str
    exp: int
    nonce: str
    sub: str = Field(min_length=1, max_length=255)
    email: str
    email_verified: bool = False
    hd: str | None = None


def start_google_sign_in(redirect_uri: str, next_path: str) -> tuple[str, GoogleSignInAttempt]:
    """Trả về địa chỉ trang đăng nhập của Google và phần cần nhớ tới khi người dùng quay lại."""
    attempt = GoogleSignInAttempt(
        state=secrets.token_urlsafe(32),
        nonce=secrets.token_urlsafe(32),
        code_verifier=secrets.token_urlsafe(48),
        next_path=next_path,
    )
    code_challenge = base64.urlsafe_b64encode(
        hashlib.sha256(attempt.code_verifier.encode()).digest()
    ).rstrip(b"=")
    query = urlencode(
        {
            "client_id": get_settings().google_client_id or "",
            "redirect_uri": redirect_uri,
            "response_type": "code",
            "scope": "openid email",
            "state": attempt.state,
            "nonce": attempt.nonce,
            "code_challenge": code_challenge.decode(),
            "code_challenge_method": "S256",
            # Luôn cho chọn tài khoản, vì nhiều người có vài tài khoản Google
            "prompt": "select_account",
        }
    )
    return f"https://accounts.google.com/o/oauth2/v2/auth?{query}", attempt


def _exchange_code(code: str, code_verifier: str, redirect_uri: str) -> str:
    """Đổi mã lấy ID token. Log chỉ ghi mã lỗi, vì phần trả lời có thể chứa dữ liệu người dùng."""
    settings = get_settings()
    client_secret = settings.google_client_secret
    try:
        response = httpx2.post(
            "https://oauth2.googleapis.com/token",
            data={
                "client_id": settings.google_client_id or "",
                "client_secret": client_secret.get_secret_value() if client_secret else "",
                "code": code,
                "code_verifier": code_verifier,
                "grant_type": "authorization_code",
                "redirect_uri": redirect_uri,
            },
            timeout=10,
        )
        response.raise_for_status()
        return _TokenResponse.model_validate_json(response.content).id_token
    except httpx2.HTTPStatusError as error:
        logger.error("Google từ chối đổi mã đăng nhập, mã %s", error.response.status_code)
        raise GoogleSignInError("Google chưa xác nhận được. Hãy thử lại") from error
    except (httpx2.HTTPError, ValidationError) as error:
        logger.error("Không lấy được danh tính từ Google: %s", type(error).__name__)
        raise GoogleSignInError("Chưa liên lạc được với Google. Hãy thử lại") from error


def _read_claims(id_token: str) -> _IdTokenClaims:
    """Đọc phần nội dung của ID token.

    Không kiểm tra chữ ký: token nhận thẳng từ Google qua HTTPS, không đi qua trình duyệt, nên chuẩn
    OpenID Connect cho phép bỏ bước này. Không dùng hàm này cho token đến từ nơi khác.
    """
    try:
        payload = id_token.split(".")[1]
        return _IdTokenClaims.model_validate_json(
            base64.urlsafe_b64decode(payload + "=" * (-len(payload) % 4))
        )
    except (IndexError, binascii.Error, ValidationError) as error:
        logger.error("ID token của Google không đúng dạng: %s", type(error).__name__)
        raise GoogleSignInError("Google chưa xác nhận được. Hãy thử lại") from error


def fetch_google_identity(
    code: str, attempt: GoogleSignInAttempt, redirect_uri: str, now: datetime | None = None
) -> GoogleIdentity:
    """Đổi mã lấy danh tính, chỉ nhận danh tính cấp cho đúng app và đúng lần đăng nhập này."""
    claims = _read_claims(_exchange_code(code, attempt.code_verifier, redirect_uri))
    if (
        claims.iss not in {"https://accounts.google.com", "accounts.google.com"}
        or claims.aud != get_settings().google_client_id
        or claims.exp <= (now or utc_now()).timestamp()
        or not hmac.compare_digest(claims.nonce.encode(), attempt.nonce.encode())
    ):
        logger.error("ID token của Google không khớp với lần đăng nhập")
        raise GoogleSignInError("Google chưa xác nhận được. Hãy thử lại")
    if not claims.email_verified:
        raise GoogleSignInError("Email của tài khoản Google này chưa được xác minh")
    email = normalize_email(claims.email)
    validate_email(email)
    return GoogleIdentity(
        subject=claims.sub,
        email=email,
        # `hd` chỉ có ở tài khoản Google Workspace. Tài khoản Google dùng email của nơi khác thì
        # Google chỉ xác minh một lần lúc đăng ký, sau đó hộp thư có thể đã đổi chủ
        is_mailbox_owner=bool(claims.hd) or email.endswith("@gmail.com"),
    )


# ---------- Tài khoản ----------
def _require_unlocked(user: User) -> User:
    if user.locked_at is not None:
        raise AccountLockedError("Tài khoản này đang bị khóa. Hãy liên hệ người quản trị")
    return user


def link_google_account(
    session: Session, user: User, identity: GoogleIdentity, now: datetime | None = None
) -> User:
    """Từ lần sau vào thẳng bằng Google. Nơi gọi phải chắc `user` là của người đang đăng nhập."""
    if user.email != identity.email or user.google_subject not in {None, identity.subject}:
        raise GoogleSignInError("Tài khoản Stoa Keep này đã nối với một tài khoản Google khác")
    user.google_subject = identity.subject
    user.email_verified_at = user.email_verified_at or now or utc_now()
    session.add(user)
    session.commit()
    session.refresh(user)
    return user


def sign_in_with_google(
    session: Session, identity: GoogleIdentity, allows_signup: bool, now: datetime | None = None
) -> tuple[User, bool]:
    """Trả về tài khoản, và có phải vừa được tạo không.

    Tự nối theo email chỉ khi cả hai bên đều chắc chắn. Tài khoản chưa xác minh email có thể do
    người khác lập bằng email này, tự nối thì hai người dùng chung một tài khoản.
    """
    linked_user = session.exec(
        select(User).where(User.google_subject == identity.subject)
    ).one_or_none()
    if linked_user is not None:
        return _require_unlocked(linked_user), False

    user = get_user_by_email(session, identity.email)
    if user is not None:
        if user.email_verified_at is None or not identity.is_mailbox_owner:
            raise PasswordRequiredError("Email này đã có tài khoản Stoa Keep")
        return link_google_account(session, _require_unlocked(user), identity, now), False

    if not allows_signup:
        raise SignupClosedError("Email này chưa có tài khoản, và Stoa Keep đang đóng đăng ký")
    new_user = create_user_with_password_hash(
        session,
        identity.email,
        "",  # chưa có mật khẩu
        email_verified_at=now or utc_now(),
        google_subject=identity.subject,
    )
    return new_user, True

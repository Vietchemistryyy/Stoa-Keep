"""Logic nghiệp vụ của module góp ý. Không biết gì về HTTP.

Góp ý là dữ liệu người dùng chủ động gửi cho admin. Vì vậy các hàm dành cho admin ở cuối file đọc
được góp ý của mọi người, và chỉ route đòi `CurrentAdmin` được gọi chúng (ADR-0010).
"""

from datetime import datetime, timedelta

from sqlmodel import Session, col, func, select, update

from stoa_keep.core.clock import utc_now
from stoa_keep.core.notifications import Notification
from stoa_keep.core.push import PushMessage
from stoa_keep.core.users import User
from stoa_keep.modules.feedback.models import FeedbackMessage
from stoa_keep.modules.feedback.schemas import FeedbackDraft


class FeedbackError(ValueError):
    """Lỗi nghiệp vụ của module góp ý; thông báo viết cho người dùng đọc."""


class TooMuchFeedbackError(FeedbackError):
    def __init__(self) -> None:
        super().__init__("Bạn đã gửi 20 góp ý trong 24 giờ qua. Hãy thử lại sau.")


class FeedbackNotFoundError(FeedbackError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy góp ý này")


def send_feedback(
    session: Session, user_id: int, draft: FeedbackDraft, now: datetime | None = None
) -> FeedbackMessage:
    """Mỗi người gửi tối đa 20 góp ý trong 24 giờ, để không ai làm ngập trang của admin."""
    now = now or utc_now()
    sent_count = session.exec(
        select(func.count())
        .select_from(FeedbackMessage)
        .where(
            FeedbackMessage.user_id == user_id,
            col(FeedbackMessage.created_at) > now - timedelta(days=1),
        )
    ).one()
    if sent_count >= 20:
        raise TooMuchFeedbackError()
    message = FeedbackMessage(
        user_id=user_id, kind=draft.kind, content=draft.content, created_at=now
    )
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def mark_results_seen(session: Session, user_id: int) -> None:
    session.exec(
        update(FeedbackMessage)
        .where(
            col(FeedbackMessage.user_id) == user_id,
            col(FeedbackMessage.has_unseen_result).is_(True),
        )
        .values(has_unseen_result=False)
    )
    session.commit()


def result_notifications(session: Session, user: User) -> list[Notification]:
    """Báo người gửi khi góp ý đã được xử lý, đăng ký trong main.py. Mở trang góp ý là hết."""
    count = session.exec(
        select(func.count())
        .select_from(FeedbackMessage)
        .where(FeedbackMessage.user_id == user.id, col(FeedbackMessage.has_unseen_result).is_(True))
    ).one()
    if not count:
        return []
    return [
        Notification(
            key="feedback-result",
            title="Góp ý của bạn",
            detail=f"{count} góp ý đã được xử lý",
            path="/feedback",
            count=count,
        )
    ]


def list_sent_feedback(session: Session, user_id: int) -> list[FeedbackMessage]:
    """20 góp ý gần nhất của một người, mới nhất trước."""
    return list(
        session.exec(
            select(FeedbackMessage)
            .where(FeedbackMessage.user_id == user_id)
            .order_by(col(FeedbackMessage.created_at).desc(), col(FeedbackMessage.id).desc())
            .limit(20)
        ).all()
    )


# ---------- Dành cho admin ----------


def count_waiting_feedback(session: Session) -> int:
    return session.exec(
        select(func.count())
        .select_from(FeedbackMessage)
        .where(col(FeedbackMessage.handled_at).is_(None))
    ).one()


def waiting_notifications(session: Session, user: User) -> list[Notification]:
    """Báo admin có góp ý đang chờ, đăng ký trong main.py. Người khác không có thông báo nào."""
    waiting_count = count_waiting_feedback(session) if user.is_admin else 0
    if not waiting_count:
        return []
    return [
        Notification(
            key="feedback",
            title="Góp ý của người dùng",
            detail=f"{waiting_count} góp ý đang chờ",
            path="/admin/feedback",
            count=waiting_count,
        )
    ]


def new_feedback_push(session: Session, sender: User) -> tuple[list[int], PushMessage]:
    """Thông báo đẩy cho các admin khác người gửi."""
    admin_ids = session.exec(
        select(User.id).where(col(User.is_admin).is_(True), User.id != sender.id)
    ).all()
    return list(admin_ids), PushMessage(
        key="feedback",
        title="Góp ý mới",
        body=f"{sender.shown_name} vừa gửi một góp ý",
        path="/admin/feedback",
    )


def list_feedback_with_senders(
    session: Session, is_handled: bool
) -> list[tuple[FeedbackMessage, User]]:
    """50 góp ý gần nhất của mọi người kèm người gửi, mới nhất trước."""
    handled_at = col(FeedbackMessage.handled_at)
    return list(
        session.exec(
            select(FeedbackMessage, User)
            .join(User, col(User.id) == col(FeedbackMessage.user_id))
            .where(handled_at.is_not(None) if is_handled else handled_at.is_(None))
            .order_by(col(FeedbackMessage.created_at).desc(), col(FeedbackMessage.id).desc())
            .limit(50)
        ).all()
    )


def set_feedback_handled(
    session: Session,
    admin: User,
    feedback_id: int,
    is_handled: bool,
    now: datetime | None = None,
) -> FeedbackMessage:
    """Người gửi được báo khi góp ý xử lý xong; mở lại thì thôi báo."""
    message = session.get(FeedbackMessage, feedback_id)
    if message is None:
        raise FeedbackNotFoundError()
    message.handled_at = (now or utc_now()) if is_handled else None
    message.has_unseen_result = is_handled and message.user_id != admin.id
    session.add(message)
    session.commit()
    session.refresh(message)
    return message


def feedback_result_push(message: FeedbackMessage) -> tuple[list[int], PushMessage]:
    """Không báo khi góp ý được mở lại, hoặc khi admin xử lý góp ý của chính mình."""
    preview = " ".join(message.content.split())
    preview = preview if len(preview) <= 100 else f"{preview[:99]}…"
    return [message.user_id] if message.has_unseen_result else [], PushMessage(
        key="feedback-result",
        title="Góp ý của bạn đã được xử lý",
        body=preview,
        discreet_body="Mở trang góp ý để xem",
        path="/feedback",
    )

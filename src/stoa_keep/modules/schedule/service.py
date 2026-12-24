"""Logic nghiệp vụ của module lịch trình. Không biết gì về HTTP.

Mọi hàm nhận user sở hữu và mọi truy vấn theo `id` đều kèm `user_id` (ADR-0007). Việc cần làm ngắn,
sửa nhanh nên "bản sau thắng" là đủ (system design 5.7).
"""

from dataclasses import dataclass
from datetime import date, datetime, timedelta

from sqlmodel import Session, col, func, select

from stoa_keep.core.clock import logical_day_bounds, utc_now
from stoa_keep.core.daily_review import DailyReviewSection
from stoa_keep.core.home_cards import HomeCard
from stoa_keep.core.journey import JourneyFigure
from stoa_keep.core.users import User, logical_today_for
from stoa_keep.modules.schedule.models import ScheduleTask
from stoa_keep.modules.schedule.schemas import TaskDraft, TaskStatus

REVIEW_SECTIONS = (
    DailyReviewSection(
        key="tasks",
        title="Việc trong ngày",
        order=20,
        partial_path="/schedule/partials/daily-summary",
        scripts=("tasks.js", "lamps.js"),
        is_in_scene=True,
    ),
    DailyReviewSection(
        key="tomorrow",
        title="Chọn việc cho ngày mai",
        order=30,
        partial_path="/schedule/partials/plan-tomorrow",
        scripts=("tasks.js", "lamps.js"),
        is_today_only=True,
    ),
)


class ScheduleError(ValueError):
    """Lỗi nghiệp vụ của module lịch trình; thông báo viết cho người dùng đọc."""


class TaskNotFoundError(ScheduleError):
    def __init__(self) -> None:
        super().__init__("Không tìm thấy việc này")


def get_task(session: Session, user_id: int, task_id: int) -> ScheduleTask:
    task = session.exec(
        select(ScheduleTask).where(ScheduleTask.id == task_id, ScheduleTask.user_id == user_id)
    ).first()
    if task is None:
        raise TaskNotFoundError()
    return task


def _save(session: Session, task: ScheduleTask) -> ScheduleTask:
    session.add(task)
    session.commit()
    session.refresh(task)
    return task


def create_task(session: Session, user_id: int, draft: TaskDraft) -> ScheduleTask:
    return _save(
        session,
        ScheduleTask(
            user_id=user_id,
            title=draft.title,
            note=draft.note or None,
            due_on=draft.due_on,
            planned_for=draft.planned_for,
        ),
    )


def update_task(session: Session, user_id: int, task_id: int, draft: TaskDraft) -> ScheduleTask:
    task = get_task(session, user_id, task_id)
    task.title = draft.title
    task.note = draft.note or None
    task.due_on = draft.due_on
    task.planned_for = draft.planned_for
    return _save(session, task)


def plan_task(session: Session, user_id: int, task_id: int, day: date | None) -> ScheduleTask:
    """Chọn ngày làm (SCH-02, SCH-03). None là để sau, chưa xếp vào ngày nào."""
    task = get_task(session, user_id, task_id)
    task.planned_for = day
    return _save(session, task)


def set_task_status(
    session: Session, user_id: int, task_id: int, status: TaskStatus, now: datetime | None = None
) -> ScheduleTask:
    """Đánh dấu xong, bỏ, hoặc trả về cần làm. Bấm "xong" lần nữa thì giữ giờ xong cũ."""
    task = get_task(session, user_id, task_id)
    if status != "done":
        task.completed_at = None
    elif task.completed_at is None:
        task.completed_at = now or utc_now()
    task.status = status
    return _save(session, task)


def delete_task(session: Session, user_id: int, task_id: int) -> None:
    """Xóa hẳn. Giao diện chỉ cho xóa việc đã bỏ, và hỏi lại trước khi xóa."""
    session.delete(get_task(session, user_id, task_id))
    session.commit()


# ---------- Bảng việc theo ngày ----------


@dataclass(frozen=True)
class TaskBoard:
    leftover: list[ScheduleTask]  # chưa xong của những ngày trước, chờ người dùng quyết định
    today: list[ScheduleTask]  # việc định làm hôm nay, kèm việc bất kỳ đã xong trong hôm nay
    tomorrow: list[ScheduleTask]
    later: list[ScheduleTask]  # định làm sau ngày mai, rồi tới việc chưa xếp ngày
    cancelled: list[ScheduleTask]

    @property
    def done_today_count(self) -> int:
        return sum(task.status == "done" for task in self.today)


def _list_open_tasks(session: Session, user_id: int) -> list[ScheduleTask]:
    """Việc chưa xong: ngày định làm sớm trước, rồi hạn chót sớm trước; không có ngày thì ở cuối."""
    tasks = session.exec(
        select(ScheduleTask).where(ScheduleTask.user_id == user_id, ScheduleTask.status == "todo")
    ).all()
    return sorted(
        tasks,
        key=lambda task: (task.planned_for or date.max, task.due_on or date.max, task.id),
    )


def list_done_tasks(session: Session, user: User, day: date) -> list[ScheduleTask]:
    """Việc hoàn thành trong một ngày logic, dù ban đầu định làm ngày nào."""
    start, end = logical_day_bounds(day, user.timezone, user.day_start_hour)
    return list(
        session.exec(
            select(ScheduleTask)
            .where(
                ScheduleTask.user_id == user.id,
                col(ScheduleTask.completed_at) >= start,
                col(ScheduleTask.completed_at) < end,
            )
            .order_by(col(ScheduleTask.completed_at), col(ScheduleTask.id))
        ).all()
    )


def _list_cancelled_tasks(session: Session, user_id: int) -> list[ScheduleTask]:
    return list(
        session.exec(
            select(ScheduleTask)
            .where(ScheduleTask.user_id == user_id, ScheduleTask.status == "cancelled")
            .order_by(col(ScheduleTask.updated_at).desc(), col(ScheduleTask.id).desc())
            .limit(20)
        ).all()
    )


def task_board(session: Session, user: User, now: datetime | None = None) -> TaskBoard:
    today = logical_today_for(user, now)
    tomorrow = today + timedelta(days=1)
    open_tasks = _list_open_tasks(session, user.id)
    planned = [(task.planned_for or date.max, task) for task in open_tasks]
    return TaskBoard(
        leftover=[task for day, task in planned if day < today],
        today=[task for day, task in planned if day == today]
        + list_done_tasks(session, user, today),
        tomorrow=[task for day, task in planned if day == tomorrow],
        later=[task for day, task in planned if day > tomorrow],
        cancelled=_list_cancelled_tasks(session, user.id),
    )


@dataclass(frozen=True)
class DayTasks:
    open: list[ScheduleTask]
    done: list[ScheduleTask]


def day_tasks(session: Session, user: User, day: date) -> DayTasks:
    """Việc của một ngày để tổng kết: đã xong trong ngày đó, hoặc định làm ngày đó."""
    planned = session.exec(
        select(ScheduleTask)
        .where(
            ScheduleTask.user_id == user.id,
            ScheduleTask.planned_for == day,
            ScheduleTask.status != "cancelled",
        )
        .order_by(col(ScheduleTask.id))
    ).all()
    done = list_done_tasks(session, user, day)
    done += [task for task in planned if task.status == "done" and task not in done]
    return DayTasks(open=[task for task in planned if task.status == "todo"], done=done)


def tomorrow_candidates(board: TaskBoard) -> list[ScheduleTask]:
    """Việc có thể chuyển sang ngày mai: hôm nay chưa xong, còn dở từ trước, rồi việc chưa xếp ngày.

    Việc đã xếp vào một ngày xa hơn thì người dùng đã quyết định rồi, không gợi ý lại.
    """
    unfinished = [task for task in board.today if task.status == "todo"]
    return unfinished + board.leftover + [task for task in board.later if not task.planned_for]


def journey_figure(session: Session, user: User) -> JourneyFigure:
    """Con số việc cần làm trong hồ sơ, đăng ký trong main.py."""
    count = session.exec(
        select(func.count())
        .select_from(ScheduleTask)
        .where(ScheduleTask.user_id == user.id, ScheduleTask.status == "done")
    ).one()
    return JourneyFigure(count, "việc đã làm xong")


def home_card(session: Session, user: User) -> HomeCard:
    """Thẻ việc cần làm trên trang chủ, đăng ký trong main.py."""
    board = task_board(session, user)
    return HomeCard(
        title="Việc cần làm",
        tagline="Việc nhiều đến mấy, cũng đâu vào đấy.",
        path="/schedule/tasks",
        figures=[
            (
                "Hôm nay",
                f"{board.done_today_count}/{len(board.today)} xong" if board.today else "Chưa có",
            ),
            ("Ngày mai", f"{len(board.tomorrow)} việc" if board.tomorrow else "Chưa có"),
        ],
    )

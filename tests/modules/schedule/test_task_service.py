from datetime import UTC, date, datetime, timedelta

import pytest
from pydantic import ValidationError
from sqlalchemy.exc import IntegrityError

from stoa_keep.modules.schedule import service
from stoa_keep.modules.schedule.models import ScheduleTask
from stoa_keep.modules.schedule.schemas import TaskDraft

TODAY = date(2026, 12, 22)
# 0h30 ngày 23/12 giờ Việt Nam, theo ngày logic vẫn là 22/12
NOW = datetime(2026, 12, 22, 17, 30, tzinfo=UTC)


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def add_task(db_session, user):
    def _add_task(title, planned_in=None, due_in=None):
        planned_for = None if planned_in is None else TODAY + timedelta(days=planned_in)
        due_on = None if due_in is None else TODAY + timedelta(days=due_in)
        draft = TaskDraft(title=title, planned_for=planned_for, due_on=due_on)
        return service.create_task(db_session, user.id, draft)

    return _add_task


def titles(tasks):
    return [task.title for task in tasks]


def test_board_groups_tasks_by_planned_day_not_by_deadline(db_session, user, add_task):
    add_task("hôm qua", planned_in=-1)
    add_task("hôm nay", planned_in=0, due_in=5)
    add_task("ngày mai", planned_in=1)
    add_task("tuần sau", planned_in=7)
    add_task("chưa xếp, hạn hôm nay", due_in=0)
    add_task("chưa xếp")
    board = service.task_board(db_session, user, NOW)
    assert titles(board.leftover) == ["hôm qua"]
    assert titles(board.today) == ["hôm nay"]
    assert titles(board.tomorrow) == ["ngày mai"]
    assert titles(board.later) == ["tuần sau", "chưa xếp, hạn hôm nay", "chưa xếp"]


def test_task_finished_today_counts_for_today_whatever_day_it_was_planned(
    db_session, user, add_task
):
    leftover = add_task("còn dở", planned_in=-3)
    add_task("đang chờ", planned_in=0)
    service.set_task_status(db_session, user.id, leftover.id, "done", NOW)
    board = service.task_board(db_session, user, NOW)
    assert titles(board.today) == ["đang chờ", "còn dở"]
    assert board.done_today_count == 1
    assert board.leftover == []

    next_day = service.task_board(db_session, user, NOW + timedelta(days=1))
    assert next_day.today == []
    assert titles(next_day.leftover) == ["đang chờ"]


def test_undoing_done_clears_the_completion_time(db_session, user, add_task):
    task = add_task("việc")
    service.set_task_status(db_session, user.id, task.id, "done", NOW)
    again = service.set_task_status(db_session, user.id, task.id, "done", NOW + timedelta(hours=1))
    assert again.completed_at.replace(tzinfo=UTC) == NOW
    assert service.set_task_status(db_session, user.id, task.id, "todo").completed_at is None


def test_cancelled_task_leaves_the_board_and_can_come_back(db_session, user, add_task):
    task = add_task("việc", planned_in=0)
    service.set_task_status(db_session, user.id, task.id, "cancelled")
    board = service.task_board(db_session, user, NOW)
    assert (board.today, titles(board.cancelled)) == ([], ["việc"])
    service.set_task_status(db_session, user.id, task.id, "todo")
    assert titles(service.task_board(db_session, user, NOW).today) == ["việc"]


def test_plan_moves_leftover_to_another_day_and_keeps_the_deadline(db_session, user, add_task):
    task = add_task("việc", planned_in=-1, due_in=3)
    planned = service.plan_task(db_session, user.id, task.id, TODAY)
    assert (planned.planned_for, planned.due_on) == (TODAY, TODAY + timedelta(days=3))
    assert service.plan_task(db_session, user.id, task.id, None).planned_for is None


def test_blank_title_is_rejected():
    with pytest.raises(ValidationError):
        TaskDraft(title="   ")


@pytest.mark.parametrize(
    "columns", [{"status": "unknown"}, {"status": "done"}, {"completed_at": NOW}]
)
def test_database_refuses_impossible_status(db_session, user, columns):
    db_session.add(ScheduleTask(user_id=user.id, title="việc", **columns))
    with pytest.raises(IntegrityError):
        db_session.commit()
    db_session.rollback()

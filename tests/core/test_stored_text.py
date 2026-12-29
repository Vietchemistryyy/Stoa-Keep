"""Nhật ký, chi tiêu và lịch nằm trong database ở dạng đã mã hóa (ADR-0050)."""

from datetime import UTC, date, datetime

import pytest
from alembic import command
from cryptography.fernet import Fernet
from sqlalchemy.exc import StatementError
from sqlmodel import select, text

from stoa_keep import cli
from stoa_keep.core.config import get_settings
from stoa_keep.core.encryption import UNREADABLE_TEXT, UnreadableContentError
from stoa_keep.core.money import Money
from stoa_keep.core.stored_text import encrypt_stored_text
from stoa_keep.modules.expenses import service as expenses
from stoa_keep.modules.expenses.models import Expense
from stoa_keep.modules.reflection import service as reflection
from stoa_keep.modules.reflection.models import ReflectionEntry
from stoa_keep.modules.reflection.schemas import EntryContent
from stoa_keep.modules.schedule.models import (
    ScheduleEvent,
    ScheduleEventException,
    ScheduleTask,
)


@pytest.fixture
def use_key(monkeypatch):
    """Đổi khóa giữa chừng: `use_key("")` là bỏ khóa."""

    def _use_key(key: str) -> None:
        monkeypatch.setenv("STOA_MESSAGE_ENCRYPTION_KEY", key)
        get_settings.cache_clear()

    return _use_key


@pytest.fixture
def current_key() -> str:
    return get_settings().message_encryption_key.get_secret_value()


def write_everywhere(session, user) -> None:
    """Ghi chữ "bí mật" vào mọi ô riêng tư của một người."""
    category = expenses.create_category(session, user.id, "Quỹ bí mật")
    draft = expenses.ExpenseDraft(category.id, Money(45_000, "VND"), note="Quà bí mật")
    expenses.create_expense(session, user, draft)
    session.add(
        ReflectionEntry(
            user_id=user.id,
            entry_date=date(2026, 12, 28),
            did_well="Giữ bí mật",
            could_improve="Lộ bí mật",
            do_differently="Bớt kể bí mật",
            free_text="Một bí mật 100%",
            mood=4,
        )
    )
    session.add(ScheduleTask(user_id=user.id, title="Việc bí mật", note="Chỗ bí mật"))
    event = ScheduleEvent(
        user_id=user.id,
        title="Hẹn bí mật",
        start_date=date(2026, 12, 30),
        end_date=date(2026, 12, 30),
        timezone="Asia/Ho_Chi_Minh",
    )
    session.add(event)
    session.flush()
    session.add(
        ScheduleEventException(
            event_id=event.id,
            original_date=date(2026, 12, 30),
            is_cancelled=False,
            title="Dời hẹn bí mật",
            start_date=date(2026, 12, 31),
            end_date=date(2026, 12, 31),
        )
    )
    session.commit()


def stored_texts(session) -> list[str]:
    """Chữ đang thật sự nằm trong database, không qua bước giải mã."""
    return [
        str(value)
        for query in (
            "SELECT note FROM expense",
            "SELECT name FROM expense_category WHERE NOT is_builtin",
            "SELECT did_well, could_improve, do_differently, free_text FROM reflection_entry",
            "SELECT title, note FROM schedule_task",
            "SELECT title FROM schedule_event",
            "SELECT title FROM schedule_event_exception",
        )
        for row in session.execute(text(query))
        for value in row
    ]


def stored_numbers(session) -> list[str]:
    query = "SELECT amount_minor FROM expense UNION ALL SELECT mood FROM reflection_entry"
    return [str(value) for value in session.scalars(text(query))]


def test_database_holds_no_personal_text_in_the_clear(db_session, make_user):
    write_everywhere(db_session, make_user())
    texts = stored_texts(db_session)
    assert len(texts) == 10
    assert not any("bí mật" in value for value in texts)
    assert all(value.startswith("encrypted:v1:") for value in stored_numbers(db_session))

    db_session.expire_all()
    assert db_session.exec(select(Expense)).one().note == "Quà bí mật"
    assert db_session.exec(select(Expense)).one().amount_minor == 45_000
    entry = db_session.exec(select(ReflectionEntry)).one()
    assert (entry.free_text, entry.mood) == ("Một bí mật 100%", 4)
    assert db_session.exec(select(ScheduleTask)).one().title == "Việc bí mật"
    assert db_session.exec(select(ScheduleEventException)).one().title == "Dời hẹn bí mật"


def test_old_text_stays_readable_then_gets_encrypted_once(
    db_session, make_user, use_key, current_key
):
    use_key("")
    write_everywhere(db_session, make_user())
    assert encrypt_stored_text(db_session) == 0
    before = stored_texts(db_session)
    assert all("bí mật" in value for value in before)
    task = db_session.exec(select(ScheduleTask)).one()
    updated_at = task.updated_at

    use_key(current_key)
    db_session.expire_all()
    assert db_session.exec(select(ScheduleTask)).one().title == "Việc bí mật"

    assert encrypt_stored_text(db_session) == 12 + len(expenses.DEFAULT_CATEGORIES)
    assert encrypt_stored_text(db_session) == 0
    assert not any("bí mật" in value for value in stored_texts(db_session))
    assert all(value.startswith("encrypted:v1:") for value in stored_numbers(db_session))
    db_session.expire_all()
    assert db_session.exec(select(Expense)).one().amount_minor == 45_000
    assert task.title == "Việc bí mật"
    assert task.updated_at == updated_at


def test_going_back_to_the_unencrypted_version_restores_the_original_data(
    alembic_config, db_session, make_user, use_key, current_key
):
    write_everywhere(db_session, make_user())
    db_session.close()
    use_key("")
    with pytest.raises(RuntimeError, match="STOA_MESSAGE_ENCRYPTION_KEY"):
        command.downgrade(alembic_config, "0045")
    assert not any("bí mật" in value for value in stored_texts(db_session))
    db_session.close()

    use_key(current_key)
    try:
        command.downgrade(alembic_config, "0045")
        assert all("bí mật" in value for value in stored_texts(db_session))
        assert sorted(stored_numbers(db_session)) == ["4", "45000"]
    finally:
        db_session.close()
        command.upgrade(alembic_config, "head")


def test_migrate_command_waits_for_the_next_start_before_encrypting_old_text(
    alembic_config, db_session, make_user, use_key, current_key, capsys
):
    """Lần đầu bản mới chạy, bản cũ còn nhận người dùng mà chưa biết giải mã."""
    use_key("")
    write_everywhere(db_session, make_user())
    db_session.close()
    use_key(current_key)
    command.downgrade(alembic_config, "0045")

    assert cli.main(["migrate"]) == 0
    assert "dữ liệu cũ" not in capsys.readouterr().out
    assert all("bí mật" in value for value in stored_texts(db_session))
    db_session.close()

    assert cli.main(["migrate"]) == 0
    assert "Đã mã hóa 20 ô dữ liệu cũ khác" in capsys.readouterr().out
    assert not any("bí mật" in value for value in stored_texts(db_session))


def test_wrong_key_never_overwrites_the_real_entry(db_session, make_user, use_key, current_key):
    user = make_user()
    now = datetime(2026, 12, 28, 14, tzinfo=UTC)
    day = date(2026, 12, 28)
    entry = reflection.save_entry(
        db_session, user, day, EntryContent(did_well="Đi bộ", free_text="Trời đẹp"), 0, now
    )

    use_key(Fernet.generate_key().decode())
    db_session.expire_all()
    shown = reflection.get_entry(db_session, user.id, day)
    assert shown.did_well == UNREADABLE_TEXT
    # Ô không đụng tới được form gửi lại nguyên câu thay thế
    edited = EntryContent(did_well=shown.did_well, free_text="Viết thêm")
    with pytest.raises(UnreadableContentError):
        reflection.save_entry(db_session, user, day, edited, entry.version, now)
    db_session.rollback()

    use_key(current_key)
    db_session.expire_all()
    assert reflection.get_entry(db_session, user.id, day).free_text == "Trời đẹp"


def test_saving_with_the_wrong_key_explains_instead_of_crashing(logged_in_client):
    response = logged_in_client.post(
        "/schedule/tasks",
        data={"title": UNREADABLE_TEXT},
        headers={"accept": "text/html"},
    )
    assert response.status_code == 503
    assert "không đọc được nội dung đã lưu" in response.text


def test_wrong_key_reports_an_error_instead_of_a_wrong_total(db_session, logged_in_client, use_key):
    write_everywhere(db_session, logged_in_client.user)
    assert "45.000" in logged_in_client.get("/expenses").text

    use_key(Fernet.generate_key().decode())
    response = logged_in_client.get("/expenses", headers={"accept": "text/html"})
    assert response.status_code == 503
    assert "không đọc được nội dung đã lưu" in response.text


def test_mood_outside_the_scale_is_rejected_even_without_the_service(db_session, make_user):
    user = make_user()
    db_session.add(ReflectionEntry(user_id=user.id, entry_date=date(2026, 12, 28), mood=6))
    with pytest.raises(StatementError, match="ngoài khoảng"):
        db_session.commit()

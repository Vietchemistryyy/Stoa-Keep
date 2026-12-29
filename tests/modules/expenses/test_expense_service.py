from datetime import UTC, date, datetime

import pytest
from sqlalchemy.exc import IntegrityError, StatementError
from sqlmodel import select

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.models import Expense

# 17:30 UTC ngày 16/12 là 0:30 sáng ngày 17/12 giờ Việt Nam
HALF_PAST_MIDNIGHT_IN_VIETNAM = datetime(2026, 12, 16, 17, 30, tzinfo=UTC)


@pytest.fixture
def user(make_user):
    return make_user()


@pytest.fixture
def food(db_session, user):
    return service.list_categories(db_session, user.id)[0]


def draft(category, amount="50.000", **options):
    return service.ExpenseDraft(
        category_id=category.id, amount=Money.parse(amount, "VND"), **options
    )


def test_create_expense_defaults_to_logical_today(db_session, user, food):
    expense = service.create_expense(
        db_session, user, draft(food, note="  Phở  "), now=HALF_PAST_MIDNIGHT_IN_VIETNAM
    )
    assert expense.spent_on == date(2026, 12, 16)  # vẫn là "tối nay", chưa sang ngày 17
    assert expense.amount_minor == 50_000
    assert expense.currency == "VND"
    assert expense.note == "Phở"
    assert service.expense_money(expense) == Money(50_000, "VND")


def test_create_expense_with_explicit_date_and_empty_note(db_session, user, food):
    expense = service.create_expense(
        db_session, user, draft(food, note="   ", spent_on=date(2026, 12, 1))
    )
    assert expense.spent_on == date(2026, 12, 1)
    assert expense.note is None


def test_cannot_use_archived_category_for_new_expense(db_session, user, food):
    service.set_category_archived(db_session, user.id, food.id, archived=True)
    with pytest.raises(service.CategoryArchivedError):
        service.create_expense(db_session, user, draft(food))


def test_cannot_use_other_users_category(db_session, user, make_user):
    other = make_user("other@example.com")
    others_category = service.list_categories(db_session, other.id)[0]
    with pytest.raises(service.CategoryNotFoundError):
        service.create_expense(db_session, user, draft(others_category))


def test_update_expense(db_session, user, food):
    transport = service.list_categories(db_session, user.id)[1]
    expense = service.create_expense(db_session, user, draft(food))
    updated = service.update_expense(
        db_session,
        user.id,
        expense.id,
        draft(transport, amount="30k", note="Xe ôm", spent_on=date(2026, 12, 2)),
    )
    assert updated.category_id == transport.id
    assert updated.amount_minor == 30_000
    assert updated.note == "Xe ôm"
    assert updated.spent_on == date(2026, 12, 2)


def test_update_can_keep_archived_category_but_not_switch_to_one(db_session, user, food):
    transport = service.list_categories(db_session, user.id)[1]
    expense = service.create_expense(db_session, user, draft(food))
    service.set_category_archived(db_session, user.id, food.id, archived=True)
    service.set_category_archived(db_session, user.id, transport.id, archived=True)

    service.update_expense(db_session, user.id, expense.id, draft(food, amount="60.000"))
    with pytest.raises(service.CategoryArchivedError):
        service.update_expense(db_session, user.id, expense.id, draft(transport))


def test_delete_expense(db_session, user, food):
    expense = service.create_expense(db_session, user, draft(food))
    service.delete_expense(db_session, user.id, expense.id)
    with pytest.raises(service.ExpenseNotFoundError):
        service.get_expense(db_session, user.id, expense.id)


def test_other_users_expense_is_not_found(db_session, user, food, make_user):
    expense = service.create_expense(db_session, user, draft(food))
    intruder = make_user("intruder@example.com")
    intruder_food = service.list_categories(db_session, intruder.id)[0]

    with pytest.raises(service.ExpenseNotFoundError):
        service.get_expense(db_session, intruder.id, expense.id)
    with pytest.raises(service.ExpenseNotFoundError):
        service.update_expense(db_session, intruder.id, expense.id, draft(intruder_food))
    with pytest.raises(service.ExpenseNotFoundError):
        service.delete_expense(db_session, intruder.id, expense.id)
    assert service.get_expense(db_session, user.id, expense.id).amount_minor == 50_000


def test_list_recent_expenses_newest_first(db_session, user, food):
    older = service.create_expense(db_session, user, draft(food, spent_on=date(2026, 12, 1)))
    newer = service.create_expense(db_session, user, draft(food, spent_on=date(2026, 12, 5)))
    assert [e.id for e in service.list_recent_expenses(db_session, user.id)] == [newer.id, older.id]


# ---------- Ràng buộc trong database: đúng kể cả khi bỏ qua service ----------


def test_zero_or_negative_amount_is_rejected_even_without_the_service(db_session, user, food):
    for amount in (0, -50_000):
        db_session.add(
            Expense(
                user_id=user.id,
                category_id=food.id,
                amount_minor=amount,
                currency="VND",
                spent_on=date(2026, 12, 1),
            )
        )
        with pytest.raises(StatementError, match="ngoài khoảng"):
            db_session.commit()
        db_session.rollback()


def test_database_rejects_expense_in_other_users_category(db_session, user, make_user):
    other = make_user("other@example.com")
    others_category = service.list_categories(db_session, other.id)[0]
    db_session.add(
        Expense(
            user_id=user.id,
            category_id=others_category.id,
            amount_minor=50_000,
            currency="VND",
            spent_on=date(2026, 12, 1),
        )
    )
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_database_refuses_to_delete_category_that_has_expenses(db_session, user, food):
    service.create_expense(db_session, user, draft(food))
    db_session.delete(food)
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_deleting_user_deletes_their_expenses_and_categories(db_session, user, food):
    service.create_expense(db_session, user, draft(food))
    db_session.delete(user)
    db_session.commit()
    assert db_session.exec(select(Expense)).all() == []

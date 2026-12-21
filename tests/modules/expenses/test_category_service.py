import pytest
from sqlalchemy.exc import IntegrityError

from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.models import ExpenseCategory


def names(categories):
    return [category.name for category in categories]


def test_new_user_gets_default_categories_in_order(db_session, make_user):
    user = make_user()
    assert names(service.list_categories(db_session, user.id)) == service.DEFAULT_CATEGORY_NAMES


def test_create_category_goes_last(db_session, make_user):
    user = make_user()
    category = service.create_category(db_session, user.id, "  Cà phê  ")
    assert category.name == "Cà phê"
    assert names(service.list_categories(db_session, user.id))[-1] == "Cà phê"


def test_duplicate_name_is_rejected_ignoring_case(db_session, make_user):
    user = make_user()
    with pytest.raises(service.DuplicateCategoryNameError):
        service.create_category(db_session, user.id, "ăn uống")


def test_two_users_can_have_same_category_name(db_session, make_user):
    first = make_user("a@example.com")
    second = make_user("b@example.com")
    service.create_category(db_session, first.id, "Cà phê")
    service.create_category(db_session, second.id, "Cà phê")


def test_rename_category(db_session, make_user):
    user = make_user()
    category = service.list_categories(db_session, user.id)[0]
    renamed = service.rename_category(db_session, user.id, category.id, "Ăn ngoài")
    assert renamed.name == "Ăn ngoài"
    # Đổi tên trùng chính nó (chỉ đổi hoa thường) vẫn được
    service.rename_category(db_session, user.id, category.id, "ăn ngoài")


def test_rename_to_existing_name_is_rejected(db_session, make_user):
    user = make_user()
    first, second = service.list_categories(db_session, user.id)[:2]
    with pytest.raises(service.DuplicateCategoryNameError):
        service.rename_category(db_session, user.id, second.id, first.name)


def test_archive_hides_category_but_keeps_it(db_session, make_user):
    user = make_user()
    category = service.list_categories(db_session, user.id)[0]
    service.set_category_archived(db_session, user.id, category.id, archived=True)

    assert category.name not in names(service.list_categories(db_session, user.id))
    all_categories = service.list_categories(db_session, user.id, include_archived=True)
    assert category.name in names(all_categories)

    service.set_category_archived(db_session, user.id, category.id, archived=False)
    assert category.name in names(service.list_categories(db_session, user.id))


def test_other_users_category_is_not_found(db_session, make_user):
    owner = make_user("owner@example.com")
    intruder = make_user("intruder@example.com")
    category = service.list_categories(db_session, owner.id)[0]

    with pytest.raises(service.CategoryNotFoundError):
        service.get_category(db_session, intruder.id, category.id)
    with pytest.raises(service.CategoryNotFoundError):
        service.rename_category(db_session, intruder.id, category.id, "Bị đổi")
    with pytest.raises(service.CategoryNotFoundError):
        service.set_category_archived(db_session, intruder.id, category.id, archived=True)
    assert service.get_category(db_session, owner.id, category.id).name == category.name


def test_database_enforces_unique_name_per_user(db_session, make_user):
    user = make_user()
    db_session.add(ExpenseCategory(user_id=user.id, name="Ăn uống"))
    with pytest.raises(IntegrityError):
        db_session.commit()

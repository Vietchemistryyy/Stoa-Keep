import pytest
from sqlalchemy.exc import IntegrityError

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses import service
from stoa_keep.modules.expenses.category_icons import CATEGORY_ICONS
from stoa_keep.modules.expenses.models import ExpenseCategory


def names(categories):
    return [category.name for category in categories]


def test_new_user_gets_default_categories_in_order(db_session, make_user):
    user = make_user()
    assert names(service.list_categories(db_session, user.id)) == list(service.DEFAULT_CATEGORIES)


def test_new_categories_go_before_fallback(db_session, make_user):
    user = make_user()
    service.create_category(db_session, user.id, "Quà tặng")
    category = service.create_category(db_session, user.id, "  Cà phê  ")
    assert category.name == "Cà phê"
    assert names(service.list_categories(db_session, user.id))[-3:] == [
        "Quà tặng",
        "Cà phê",
        "Khác",
    ]


def test_duplicate_name_is_rejected_ignoring_case(db_session, make_user):
    user = make_user()
    with pytest.raises(service.DuplicateCategoryNameError):
        service.create_category(db_session, user.id, "ăn uống")


def test_two_users_can_have_same_category_name(db_session, make_user):
    first = make_user("a@example.com")
    second = make_user("b@example.com")
    service.create_category(db_session, first.id, "Cà phê")
    service.create_category(db_session, second.id, "Cà phê")


def test_rename_own_category(db_session, make_user):
    user = make_user()
    category = service.create_category(db_session, user.id, "Cà phê")
    renamed = service.update_category(db_session, user.id, category.id, "Trà sữa")
    assert renamed.name == "Trà sữa"
    # Đổi tên trùng chính nó (chỉ đổi hoa thường) vẫn được
    service.update_category(db_session, user.id, category.id, "trà sữa")


def test_rename_to_existing_name_is_rejected(db_session, make_user):
    user = make_user()
    category = service.create_category(db_session, user.id, "Cà phê")
    with pytest.raises(service.DuplicateCategoryNameError):
        service.update_category(db_session, user.id, category.id, "Ăn uống")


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
        service.update_category(db_session, intruder.id, category.id, "Bị đổi")
    with pytest.raises(service.CategoryNotFoundError):
        service.set_category_archived(db_session, intruder.id, category.id, archived=True)
    assert service.get_category(db_session, owner.id, category.id).name == category.name


def test_database_enforces_unique_name_per_user(db_session, make_user):
    user = make_user()
    db_session.add(ExpenseCategory(user_id=user.id, name="Ăn uống"))
    with pytest.raises(IntegrityError):
        db_session.commit()


def spend(db_session, user, category):
    return service.create_expense(
        db_session, user, service.ExpenseDraft(category.id, Money(50_000, "VND"))
    )


def test_delete_category_moves_expenses_to_chosen_category(db_session, make_user):
    user = make_user()
    food = service.list_categories(db_session, user.id)[0]
    coffee = service.create_category(db_session, user.id, "Cà phê")
    expense = spend(db_session, user, coffee)
    service.delete_category(db_session, user.id, coffee.id, replacement_id=food.id)
    assert service.get_expense(db_session, user.id, expense.id).category_id == food.id
    assert "Cà phê" not in names(service.list_categories(db_session, user.id))


def test_category_with_expenses_needs_valid_replacement(db_session, make_user):
    user = make_user()
    other_category = service.list_categories(db_session, make_user("b@example.com").id)[0]
    hidden = service.list_categories(db_session, user.id)[0]
    coffee = service.create_category(db_session, user.id, "Cà phê")
    service.set_category_archived(db_session, user.id, hidden.id, archived=True)
    spend(db_session, user, coffee)
    for replacement_id in (None, coffee.id, hidden.id, other_category.id):
        with pytest.raises(service.ReplacementRequiredError):
            service.delete_category(db_session, user.id, coffee.id, replacement_id)
    assert service.count_expenses_by_category(db_session, user.id) == {coffee.id: 1}


def test_builtin_categories_cannot_be_renamed_or_deleted(db_session, make_user):
    user = make_user()
    for category in service.list_categories(db_session, user.id):
        with pytest.raises(service.BuiltinCategoryError):
            service.update_category(db_session, user.id, category.id, "Tên khác")
        with pytest.raises(service.BuiltinCategoryError):
            service.delete_category(db_session, user.id, category.id)
    assert names(service.list_categories(db_session, user.id)) == list(service.DEFAULT_CATEGORIES)


def test_fallback_category_cannot_be_hidden(db_session, make_user):
    user = make_user()
    fallback = service.list_categories(db_session, user.id)[-1]
    with pytest.raises(service.FallbackCategoryError):
        service.set_category_archived(db_session, user.id, fallback.id, archived=True)


def test_database_allows_one_fallback_per_user(db_session, make_user):
    user = make_user()
    db_session.add(ExpenseCategory(user_id=user.id, name="Khác nữa", is_fallback=True))
    with pytest.raises(IntegrityError):
        db_session.commit()


def test_default_categories_have_their_own_icons(db_session, make_user):
    categories = service.list_categories(db_session, make_user().id)
    assert {category.name: category.icon for category in categories} == service.DEFAULT_CATEGORIES
    assert set(service.DEFAULT_CATEGORIES.values()) <= set(CATEGORY_ICONS)


def test_icon_can_be_chosen_and_changed(db_session, make_user):
    user = make_user()
    assert service.create_category(db_session, user.id, "Xem phim").icon == "tag"
    category = service.create_category(db_session, user.id, "Mèo", "pet")
    assert category.icon == "pet"
    # Chỉ đổi tên thì giữ hình đang có
    assert service.update_category(db_session, user.id, category.id, "Mèo Mun").icon == "pet"
    assert service.update_category(db_session, user.id, category.id, "Mèo", "gift").icon == "gift"


def test_unknown_icon_is_rejected(db_session, make_user):
    user = make_user()
    category = service.create_category(db_session, user.id, "Mèo", "pet")
    with pytest.raises(service.UnknownCategoryIconError):
        service.create_category(db_session, user.id, "Chó", "dragon")
    with pytest.raises(service.UnknownCategoryIconError):
        service.update_category(db_session, user.id, category.id, "Mèo", "dragon")

from stoa_keep.core.money import Money
from stoa_keep.modules.expenses.colonnade import build_colonnade
from stoa_keep.modules.expenses.models import ExpenseCategory
from stoa_keep.modules.expenses.service import CategoryShare


def categories_named(*names):
    return [ExpenseCategory(user_id=1, name=name) for name in names]


def shares_of(*amounts):
    return [
        CategoryShare(f"Mục {position}", "tag", Money(amount, "VND"), 1)
        for position, amount in enumerate(amounts, start=1)
    ]


def test_column_height_is_proportional_to_spending():
    columns = build_colonnade(shares_of(2_000_000, 500_000, 1_000), [])
    assert [column.height_percent for column in columns] == [100, 25, 0.1]


def test_categories_without_spending_fill_a_short_row():
    [food, *waiting] = build_colonnade(
        [CategoryShare("Ăn uống", "food", Money(36_600, "VND"), 100)],
        categories_named("Ăn uống", "Đi lại", "Khác"),
    )
    assert (food.name, food.height_percent) == ("Ăn uống", 100)
    assert [(column.name, column.total) for column in waiting] == [("Đi lại", None), ("Khác", None)]


def test_category_spent_only_in_previous_month_has_no_column():
    [food, transport] = build_colonnade(
        [
            CategoryShare("Ăn uống", "food", Money(36_600, "VND"), 100),
            CategoryShare("Đi lại", "transport", Money.zero("VND"), 0),
        ],
        categories_named("Ăn uống", "Đi lại"),
    )
    assert (food.name, food.height_percent) == ("Ăn uống", 100)
    assert (transport.name, transport.total) == ("Đi lại", None)


def test_row_without_any_spending_has_at_most_seven_places():
    names = [f"Mục {position}" for position in range(12)]
    assert len(build_colonnade([], categories_named(*names))) == 7


def test_smallest_categories_are_merged_when_there_are_more_than_nine():
    nine = build_colonnade(shares_of(*[100] * 9), categories_named("Chưa chi"))
    assert [column.name for column in nine] == [f"Mục {position}" for position in range(1, 10)]

    ten = build_colonnade(shares_of(900, 800, 700, 600, 500, 400, 300, 200, 60, 40), [])
    assert len(ten) == 9
    assert (ten[-1].name, ten[-1].total) == ("Còn lại", Money(100, "VND"))

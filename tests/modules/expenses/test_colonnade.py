from stoa_keep.core.money import Money
from stoa_keep.modules.expenses.colonnade import build_colonnade
from stoa_keep.modules.expenses.service import CategoryShare


def shares_of(*amounts):
    return [
        CategoryShare(f"Mục {position}", "tag", Money(amount, "VND"), 1)
        for position, amount in enumerate(amounts, start=1)
    ]


def test_column_height_is_proportional_to_spending():
    columns = build_colonnade(shares_of(2_000_000, 500_000, 1_000))
    assert [column.height_percent for column in columns] == [100, 25, 0.1]


def test_no_columns_without_spending():
    assert build_colonnade([]) == []


def test_smallest_categories_are_merged_when_there_are_more_than_nine():
    nine = build_colonnade(shares_of(*[100] * 9))
    assert [column.name for column in nine] == [f"Mục {position}" for position in range(1, 10)]

    ten = build_colonnade(shares_of(900, 800, 700, 600, 500, 400, 300, 200, 60, 40))
    assert len(ten) == 9
    assert (ten[-1].name, ten[-1].total) == ("Còn lại", Money(100, "VND"))

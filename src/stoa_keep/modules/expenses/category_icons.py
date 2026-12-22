"""Hình và màu của danh mục chi tiêu.

Database chỉ lưu `key`. Thêm hình mới thì thêm một dòng ở đây; đừng đổi hay bỏ `key` đã có người
dùng. Hình vẽ trên khung 24x24, chỉ có nét. Màu ở mức vừa để đứng cạnh nhau vẫn phân biệt được, và
không bao giờ là dấu hiệu duy nhất: chỗ nào có màu cũng có hình hoặc tên danh mục.
"""

from dataclasses import dataclass


@dataclass(frozen=True)
class CategoryIcon:
    key: str
    label: str
    color: str
    drawing: str


CATEGORY_ICONS = {
    icon.key: icon
    for icon in (
        CategoryIcon(
            "tag",
            "Nhãn",
            "#6f7d8c",
            '<path d="M4 5v6l9 9 7-7-9-9H5a1 1 0 0 0-1 1z"/><circle cx="8.5" cy="8.5" r="1.2"/>',
        ),
        CategoryIcon(
            "food",
            "Bát ăn",
            "#c65d3b",
            '<path d="M4 11h16a8 8 0 0 1-16 0zM8 20h8M9 4c-1 1.5 1 2.5 0 4M13 4c-1 1.5 1 2.5'
            ' 0 4"/>',
        ),
        CategoryIcon(
            "coffee",
            "Cốc cà phê",
            "#96501f",
            '<path d="M5 9h11v6a4 4 0 0 1-4 4H9a4 4 0 0 1-4-4zM16 10h2a2 2 0 0 1 0 5h-2M9'
            ' 3v3M12.5 3v3"/>',
        ),
        CategoryIcon(
            "transport",
            "Xe",
            "#6f9a2e",
            '<path d="M6 17H4V8a3 3 0 0 1 3-3h10a3 3 0 0 1 3 3v9h-2M10 17h4M4 11.5h16M12 5v6.5"/>'
            '<circle cx="8" cy="17.5" r="2"/><circle cx="16" cy="17.5" r="2"/>',
        ),
        CategoryIcon(
            "home",
            "Ngôi nhà",
            "#3a7ebd",
            '<path d="M4 11l8-7 8 7M6 10v10h12V10M10 20v-6h4v6"/>',
        ),
        CategoryIcon(
            "shopping",
            "Túi mua sắm",
            "#8a4f9c",
            '<path d="M5 8h14l-1 12H6zM9 8a3 3 0 0 1 6 0"/>',
        ),
        CategoryIcon(
            "health",
            "Trái tim",
            "#2fa896",
            '<path d="M12 20S4 15 4 9.5A4 4 0 0 1 12 8a4 4 0 0 1 8 1.5C20 15 12 20 12 20z"/>',
        ),
        CategoryIcon(
            "entertainment",
            "Vé xem phim",
            "#6a6bb5",
            '<path d="M4 7h16v3a2 2 0 0 0 0 4v3H4v-3a2 2 0 0 0 0-4zM14 7v10"/>',
        ),
        CategoryIcon(
            "study",
            "Quyển sách",
            "#cfa62e",
            '<path d="M12 7c-2-2-5-2-8-2v13c3 0 6 0 8 2 2-2 5-2 8-2V5c-3 0-6 0-8 2zM12 7v13"/>',
        ),
        CategoryIcon(
            "gift",
            "Hộp quà",
            "#b04068",
            '<path d="M4 9h16v4H4zM6 13v7h12v-7M12 9v11M12 9S7 9 8 6s4 0 4 3zM12 9s5 0 4-3-4'
            ' 0-4 3z"/>',
        ),
        CategoryIcon(
            "savings",
            "Đồng tiền",
            "#a8862a",
            '<circle cx="12" cy="12" r="8"/>'
            '<path d="M12 8v8M14.5 9.5c-1-1-5-1-5 .8 0 2.2 5 1.2 5 3.4 0 1.8-4 1.8-5 .8"/>',
        ),
        CategoryIcon(
            "family",
            "Gia đình",
            "#c0607a",
            '<circle cx="8.5" cy="8" r="3"/><circle cx="16" cy="9.5" r="2.3"/>'
            '<path d="M3 19c0-3.5 2.5-5.5 5.5-5.5S14 15.5 14 19M15 14c3 0 5.5 1.5 5.5 5"/>',
        ),
        CategoryIcon(
            "bills",
            "Hóa đơn",
            "#4c8a86",
            '<path d="M6 4h12v16l-2-1.5-2 1.5-2-1.5-2 1.5-2-1.5L6 20zM9 9h6M9 13h6"/>',
        ),
        CategoryIcon(
            "travel",
            "Va li",
            "#4b8fa8",
            '<path d="M5 8h14v11H5zM9 8V5h6v3M9 8v11M15 8v11"/>',
        ),
        CategoryIcon(
            "pet",
            "Dấu chân",
            "#9a6f4a",
            '<path d="M12 12c-3 0-5 3-5 5s2 2.5 5 2.5 5-.5 5-2.5-2-5-5-5z"/>'
            '<circle cx="6" cy="10.5" r="1.5"/><circle cx="10" cy="6.5" r="1.5"/>'
            '<circle cx="14" cy="6.5" r="1.5"/><circle cx="18" cy="10.5" r="1.5"/>',
        ),
        CategoryIcon(
            "other",
            "Ba chấm",
            "#857f72",
            '<circle cx="6" cy="12" r="1.3"/>'
            '<circle cx="12" cy="12" r="1.3"/>'
            '<circle cx="18" cy="12" r="1.3"/>',
        ),
    )
}

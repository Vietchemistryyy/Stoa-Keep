# Migration database (Alembic)

Mỗi thay đổi bảng là một file migration trong `versions/`, có cả `upgrade` và `downgrade`.

```bash
uv run alembic upgrade head                                   # áp dụng mọi migration
uv run alembic downgrade -1                                   # lùi một migration
uv run alembic revision --autogenerate --rev-id 0002 -m "add expense table"   # sinh migration mới
```

Quy ước: `--rev-id` là số thứ tự 4 chữ số tăng dần, `-m` mô tả bằng tiếng Anh. File sinh ra
có tên dạng `0002_add_expense_table.py`. Luôn đọc lại file tự sinh trước khi commit.

## Thay đổi gì

<!-- Mô tả ngắn thay đổi trong PR này. -->

## Vì sao

<!-- Liên kết issue: Closes #<số issue> -->

## Cách kiểm tra

<!-- Lệnh đã chạy, bước thử bằng tay, ảnh chụp nếu có giao diện. -->

## Checklist

- [ ] Tên nhánh và commit theo quy ước trong `docs/process.md`
- [ ] Có test cho thay đổi
- [ ] `uv run ruff check . && uv run ruff format --check . && uv run mypy && uv run pytest` chạy xanh
- [ ] Migration (nếu có) viết được chiều `downgrade`
- [ ] Tài liệu cập nhật nếu đổi cách chạy hoặc cấu hình

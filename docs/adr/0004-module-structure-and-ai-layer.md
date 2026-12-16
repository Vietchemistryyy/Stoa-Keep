# ADR-0004: Cấu trúc theo lớp và module AI dùng chung

- Trạng thái: Chấp nhận
- Ngày: 2026-12-16

## Bối cảnh

App sẽ có nhiều tính năng (suy ngẫm, chi tiêu, lịch trình) và sau này nhiều tính năng dùng AI.
Code do một người viết nhanh (có AI hỗ trợ) dễ rối dần nếu không có ranh giới rõ. Nhà cung cấp AI
chưa chọn và có thể đổi.

## Quyết định

- Modular monolith, chia `src/stoa_keep` thành bốn lớp: `core` (hạ tầng), `web` (giao diện chung),
  `modules/<tên>` (mỗi tính năng một package: `models`, `schemas`, `service`, `router`),
  `ai` (module AI dùng chung).
- Quy tắc phụ thuộc ghi trong `docs/architecture.md` và được kiểm tra tự động bằng
  `tests/test_architecture.py`. Module nghiệp vụ không import lẫn nhau.
- Mọi lời gọi AI đi qua interface `AIProvider` lấy từ `get_ai_provider()`. Chỉ file provider trong
  `ai/providers/` được import SDK của nhà cung cấp. Prompt để trong `ai/prompts/*.md`.
- Mặc định `STOA_AI_PROVIDER=disabled`: app chạy được khi chưa có key.

## Cố ý không làm

Tách microservice, framework agent (LangChain...), vector database. Chỉ thêm khi có tính năng cần,
bằng một ADR mới.

## Hệ quả

- Đổi nhà cung cấp AI chỉ cần thêm một file provider và đổi biến môi trường.
- Test không gọi mạng: dùng provider giả.
- Khi một module cần tách thành service riêng, ranh giới đã có sẵn.

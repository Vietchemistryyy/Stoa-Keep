# Quy trình làm việc

Một task = một issue = một nhánh = một PR vào `main`. Có hai chốt duyệt: kế hoạch trước khi code,
và diff trước khi merge.

## Các bước của một task

1. **Requirement**: mô tả ý tưởng, chuẩn hóa thành issue theo template (user story, tiêu chí hoàn
   thành, ngoài phạm vi).
2. **Clarify**: hỏi lại các điểm mơ hồ cho tới khi tiêu chí đo được. Câu trả lời ghi vào issue.
3. **Planning**: kế hoạch kỹ thuật ngay trong issue (model, route, template, migration, test), chia
   thành task nhỏ, mỗi task gói gọn trong một PR dưới khoảng 400 dòng.
4. **Review kế hoạch**: chủ dự án duyệt hoặc yêu cầu sửa. Quyết định kiến trúc lớn ghi thành ADR
   trong `docs/adr/`.
5. **Implement**: nhánh theo quy ước bên dưới, code kèm test, commit theo Conventional Commits.
6. **PR + CI**: PR theo template. CI phải xanh mới review. Đang làm dở thì mở PR ở dạng nháp (draft): CI
   không chạy cho PR nháp, chỉ chạy khi bấm "Ready for review". Các thay đổi `chore`, `ci`, `docs`,
   `test` không bắt buộc tách thì gộp chung một PR để giảm số PR và số lượt chạy CI.
7. **Code review**: chủ dự án xem diff trên GitHub; sửa theo comment cho tới khi được approve.
8. **Merge**: squash merge, issue tự đóng, môi trường `develop` tự cập nhật.
9. **Release**: cuối sprint gắn tag rc để lên `staging`; khi staging dùng ổn, gắn tag chính thức
   để lên `production`. Mỗi bước cần approve trong GitHub Actions.

## Definition of Done

- Tiêu chí trong issue đạt.
- Có test, CI xanh.
- Tài liệu cập nhật nếu đổi cách chạy hoặc cấu hình.
- Đã chạy được trên `develop`.

## Sprint

- Sprint dài 2 tuần, mỗi sprint là một milestone trên GitHub.
- Bảng GitHub Projects có các cột: Backlog, Sprint, Đang làm, Review, Xong.
- Cuối sprint: demo trên `staging`, duyệt release, retro ngắn, checklist vận hành (xem backup, test
  restore).

## Quy ước đặt tên và trình bày

Mọi tên phải đọc là hiểu, không có chuỗi số hay ký tự ngẫu nhiên. Không dùng emoji trong code,
commit, PR, issue và tài liệu.

| Thứ được đặt tên | Quy ước | Ví dụ |
|---|---|---|
| Nhánh | `<loại>/<mô-tả-ngắn>`, chữ thường, nối bằng gạch ngang; loại là `feat`, `fix`, `docs`, `chore`, `refactor`, `test`, `ci` | `feat/expense-entry-form`, `docs/tech-stack-and-process` |
| Commit | Conventional Commits `<loại>(<phạm vi, tùy chọn>): <mô tả>`, loại bằng tiếng Anh, mô tả bằng tiếng Việt | `feat(expense): thêm form ghi khoản chi` |
| Tiêu đề PR | Cùng định dạng với commit | `feat(expense): thêm form ghi khoản chi` |
| Tiêu đề issue | Động từ + đối tượng, tiếng Việt | `Thêm form ghi khoản chi` |
| Biến, hàm, bảng, cột | Tiếng Anh, đủ nghĩa, không viết tắt trừ `id`, `url`, `db` | `expense_amount`, không phải `amt` hay `x1` |
| File ADR | Số thứ tự 4 chữ số + chủ đề | `docs/adr/0001-tech-stack.md` |
| Version, tag | Semantic Versioning | `v0.2.0`, `v0.3.0-rc.1` |
| Môi trường | Đúng bốn tên, dùng giống nhau ở mọi nơi | `development` (local), `develop`, `staging`, `production` |

Loại commit thường dùng: `feat` (tính năng), `fix` (sửa lỗi), `docs` (tài liệu), `refactor` (sửa code
không đổi hành vi), `test`, `ci`, `chore` (việc lặt vặt: cập nhật thư viện, cấu hình).

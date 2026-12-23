# Skill cho coding agent

Skill bên thứ ba, chép thẳng vào repo ở phiên bản cố định. Phiên cloud của Claude Code không tự cài plugin
khai báo trong `settings.json`, nên chép file là cách để phiên nào mở repo cũng có. Khi skill mâu thuẫn
với `AGENTS.md`, `AGENTS.md` đúng; các điểm cần lưu ý nằm ở mục 10 của file đó.

| Nguồn | Phiên bản | Giấy phép | Skill |
|---|---|---|---|
| [DietrichGebert/ponytail](https://github.com/DietrichGebert/ponytail) | v5.4.0 (`4b36f09`) | MIT | `ponytail`, `ponytail-review`, `ponytail-audit`, `ponytail-debt` |
| [obra/superpowers](https://github.com/obra/superpowers) | v7.1.0 (`522986d`) | MIT | `using-superpowers`, `brainstorming`, `writing-plans`, `executing-plans`, `subagent-driven-development`, `dispatching-parallel-agents`, `test-driven-development`, `systematic-debugging`, `verification-before-completion`, `requesting-code-review`, `receiving-code-review`, `using-git-worktrees`, `finishing-a-development-branch` |
| [anthropics/skills](https://github.com/anthropics/skills) | `719bc4d` | Apache-2.0 | `frontend-design` |
| [anthropics/knowledge-work-plugins](https://github.com/anthropics/knowledge-work-plugins) | `cda82fc` | Apache-2.0 | `design-critique`, `accessibility-review`, `system-design`, `architecture` |

Toàn văn giấy phép ở `licenses/`, riêng `frontend-design` có `LICENSE.txt` trong thư mục của nó.

## Đã sửa so với bản gốc

- Emoji đổi thành chữ (`[OK]`, `[NO]`, `[?]`) hoặc bỏ, theo quy ước của repo.
- Bỏ tiền tố `superpowers:` khi skill gọi nhau, vì ở đây chúng là skill thường, không phải plugin.
- Bỏ dòng trỏ tới `CONNECTORS.md`, file này không được chép theo.

## Không cài

- Hook của `ponytail` và `superpowers`: chúng tự chạy lệnh và chèn hướng dẫn vào mọi phiên.
- `ponytail-task-to-pr`: tự push và đăng nhiều vòng nhận xét lên GitHub. `ponytail-gain`, `ponytail-help`:
  chỉ hiển thị số liệu và trợ giúp của bản plugin.
- `diagnosing-superpowers`: gom nội dung phiên làm việc để báo lỗi cho tác giả. `writing-skills`: dùng để
  viết skill mới, không liên quan tới app.

`SUPERPOWERS_DISABLE_TELEMETRY` trong `.claude/settings.json` chặn trang xem mockup của `brainstorming` tải
logo từ máy chủ của tác giả.

## Cập nhật

Đọc diff giữa phiên bản đang ghim và phiên bản mới ở repo gốc, chép thư mục skill đè lên, áp dụng lại các
điểm đã sửa ở trên rồi cập nhật bảng.

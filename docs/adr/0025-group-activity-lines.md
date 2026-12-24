# ADR-0025: Dòng báo trong cuộc trò chuyện là tin nhắn có loại

- Trạng thái: Đề xuất
- Ngày: 2026-12-24

## Bối cảnh

Thêm người, chia sẻ lịch sử, rời nhóm hay ghim tin diễn ra im lặng, nên cả nhóm không biết ai vừa làm gì. Người
dùng muốn có dòng báo ngay trong khung chat như Microsoft Teams.

## Quyết định

- Mỗi dòng báo là một `group_message` có cột `activity`, tạo cùng giao dịch với việc vừa làm
  (`groups/activity.py`). Nhờ vậy nó dùng chung thứ tự, cập nhật vài giây một lần và phần lịch sử được chia sẻ
  (ADR-0016, 0021).
- Người được nhắc tới nằm ở bảng `group_activity_person`, không lưu tên. Câu chữ viết lúc đọc: đổi tên thì theo
  tên mới, xóa tài khoản thì tên mất hẳn, và mỗi người đọc thấy chữ "bạn" ở đúng chỗ.
- Dòng ghim nhớ tin được ghim ở `about_message_id`. Chỉ hiện đường dẫn khi người xem đọc được tin đó.
- Không tính là chưa đọc, trừ với người vừa được thêm vào nhóm. Tin cũ được chia sẻ lúc thêm cũng không tính.
- Không xóa, ghim, thả cảm xúc được vào dòng báo. File xuất dữ liệu bỏ qua chúng.

## Phương án đã cân nhắc

- Bảng riêng cho dòng báo: `group_message` sạch hơn, nhưng mọi chỗ đọc tin phải ghép hai nguồn theo thứ tự, gồm cả
  phân trang và cập nhật.
- Lưu sẵn cả câu: đơn giản hơn, nhưng tên cũ nằm lại sau khi đổi tên hoặc xóa tài khoản.

## Hệ quả

- Truy vấn nào chỉ cần tin người dùng viết thì phải lọc `activity IS NULL`.
- Ghim và bỏ ghim tính chung giới hạn 20 lần mỗi phút với gửi tin, để không ai làm ngập cuộc trò chuyện.
- Việc đã xảy ra trước khi có tính năng này thì không có dòng báo.
- Hạ migration 0027 sẽ xóa các dòng báo.

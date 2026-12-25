# ADR-0042: Dịch tin bằng bộ dịch có sẵn trong trình duyệt

- Trạng thái: Chấp nhận
- Ngày: 2026-12-25

## Bối cảnh

Người dùng muốn dịch tin ngay trong chat (#206). Tin là nội dung riêng, đang được mã hóa khi lưu (ADR-0031), và app
chạy trên các dịch vụ miễn phí.

## Quyết định

- Dùng [Translator API và Language Detector API](https://developer.chrome.com/docs/ai/translator-api) của trình duyệt. App
  không gửi tin tới dịch vụ dịch nào và không tốn tiền.
- Luôn dịch sang tiếng Việt. Bản dịch hiện dưới tin, chỉ trên máy người bấm, không được lưu.
- Trình duyệt không có hai API này thì mục "Dịch" không hiện.

## Phương án đã cân nhắc

- [Google Cloud Translation](https://cloud.google.com/translation/pricing): chạy trên mọi trình duyệt, 500.000 ký tự đầu mỗi
  tháng miễn phí rồi 20 USD mỗi triệu. [Google nói](https://docs.cloud.google.com/translate/data-usage) không dùng chữ gửi
  lên để huấn luyện, nhưng tin vẫn phải rời app dưới dạng chữ thường.
- [DeepL](https://support.deepl.com/hc/en-us/articles/360021200939-DeepL-API-Free): gói miễn phí hiện chỉ có tổng cộng một
  triệu ký tự, không làm mới hằng tháng.

## Hệ quả

- Lúc quyết định, chỉ Chrome và Edge trên máy tính có. Safari, Firefox và iPhone thì chưa. Chrome trên Android được ghi là
  có từ bản 161.
- Lần đầu dịch một ngôn ngữ thì trình duyệt phải tải bộ dịch về máy.
- Tin quá ngắn có thể bị nhận sai ngôn ngữ.

# Chat trên website: câu cố định trả lời theo mẫu, câu khác gọi API

Ngày 29/11/2026. Trạng thái: **chờ duyệt**. Cỡ: thay đổi nhỏ (một module Odoo).

## Mục đích

Khách hỏi trong khung chat trên website về những thứ thuộc tiệm: giờ mở cửa, giờ đóng cửa,
gợi ý món, giá, số lượng còn đang bán. Câu cố định được trả lời ngay theo mẫu.
Câu không có mẫu được gửi tới một API AI.

## Mục tiêu, không làm, không được xảy ra

- **Mục tiêu:** khách hỏi nhiều câu liên tiếp trong một cuộc chat; hiểu tiếng Việt có dấu và không dấu;
  giá và số còn lấy trực tiếp từ Odoo.
- **Không làm lần này:** đặt hàng qua chat; sửa mẫu trả lời trên giao diện Odoo; nhớ câu hỏi trước
  khi gọi API; thay đổi bot Telegram.
- **Không được xảy ra:** lộ doanh thu, lô hàng hay dữ liệu khách hàng; bot tự bịa giá;
  API lỗi làm khung chat đứng; khóa API nằm trong git.

## Ràng buộc

- Odoo 20 Community, dùng live chat có sẵn của website.
- API tương thích OpenAI, kiểu `chat/completions` hoặc `responses` như `bot/ai_agent.py`.

## Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| **1. Module Odoo (đề xuất)** | Trả lời ngay trong Odoo; không chạy thêm tiến trình; không cần khóa API Odoo | Phải chép module lên máy chủ và khởi động lại Odoo |
| 2. Dịch vụ riêng đọc chat qua API Odoo, dùng lại `ai_agent.py` | Không cài module vào Odoo | Thêm một tiến trình chạy liên tục và một khóa API Odoo; trễ do phải hỏi định kỳ; vẫn phải giữ kịch bản chat không bị đóng |
| 3. Chỉ cấu hình trên giao diện Odoo (quy tắc tự động) | Không cần SSH | Đoạn mã trong quy tắc không gọi được API bên ngoài, nên không đáp ứng yêu cầu |

Chọn cách 1.

## Cách hoạt động

Module `tini_chatbot`, đặt trong `odoo-local/addons/`.

- Thêm cờ trả lời tự động cho bước kịch bản chatbot. Kịch bản có **một** bước nhập tự do mang cờ này,
  nội dung bước là lời chào.
- Với bước đó: không coi là bước cuối; sau mỗi câu của khách thì quay lại chính nó và đăng câu trả lời.
- Thứ tự trả lời: (1) khớp rõ ràng một mẫu, (2) nếu không thì gọi API, (3) API lỗi hoặc chưa cấu hình
  thì báo chưa trả lời được và đưa số điện thoại.

### Câu cố định

| Khách hỏi | Trả lời |
|---|---|
| Giờ mở cửa, giờ đóng cửa | Mở cửa 7:30 – 21:00 hằng ngày |
| Địa chỉ, số điện thoại | 127 Võ Văn Ngân, Linh Chiểu, Thủ Đức; 028 3722 5986 |
| Giá một món | Giá hiện tại; nhiều cỡ thì ghi khoảng giá |
| Một món còn không | Số bán được hiện tại (đã trừ hàng đang giữ cho đơn) |
| Gợi ý món, có thể kèm mức giá | Tối đa 3 món đang còn |

Không nhận ra tên món hoặc câu có ý khác ngoài mẫu thì chuyển sang API.

### Gọi API

- Gửi đi: quy tắc trả lời, giờ, địa chỉ, danh sách món **đang đăng bán** (tên, giá, số còn),
  và câu của khách (tối đa 500 ký tự). Không dùng tool calling vì danh mục đủ nhỏ để gửi một lần.
- Chờ tối đa 15 giây. Tối đa 10 lần gọi cho mỗi cuộc chat. Hạn mức theo ngày đặt ở nhà cung cấp API.
- Câu trả lời được đăng dưới dạng văn bản thuần.
- Cấu hình trong Odoo (Cài đặt > Kỹ thuật > Tham số hệ thống): `tini_chatbot.api_url`,
  `tini_chatbot.api_key`, `tini_chatbot.model`, `tini_chatbot.api_style`.
  Chủ hệ thống tự nhập khóa.

## Triển khai và gỡ

Sao lưu database → chép module lên máy chủ → khởi động lại Odoo → cài module →
gắn kịch bản vào kênh live chat của website → thử như khách.
Gỡ: bỏ kịch bản khỏi kênh, hoặc gỡ module.

## Kiểm tra

- Test chạy không cần Odoo cho phần khớp mẫu (có dấu, không dấu, câu không khớp).
- Trên website: câu đầu tiên, ba câu liên tiếp, câu ngoài mẫu, trường hợp API lỗi.

## Chưa chắc

- Cơ chế hỏi liên tục mới đọc từ mã nguồn Odoo bản `20261107`; máy chủ chạy `20261123`; chưa chạy thử.
- Chưa biết máy chủ chạy Odoo bằng Docker hay cài trực tiếp.

## Người làm tự quyết

Tên trường, câu chữ của mẫu, cách nhận diện từ khóa.

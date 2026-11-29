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

- Odoo 20 Community (`20.0-20261123`), dùng live chat có sẵn của website.
- API tương thích OpenAI, kiểu `chat/completions` hoặc `responses` như `bot/ai_agent.py`.
- Máy chủ chạy Docker Compose của repo này (`deploy/docker-compose.yml` cùng
  `deploy/docker-compose.web.yml` cho Caddy), 2 CPU, 3,8 GB RAM, Odoo không đặt `workers`.
- `/mnt/extra-addons` trong container Odoo đang trống và chưa nối với thư mục nào của repo.
- `.env` trên máy chủ đã có khóa và cấu hình AI (endpoint Gemini) mà bot Telegram đang dùng.
- `deploy/Caddyfile` và `deploy/docker-compose.web.yml` mới chỉ có trên máy chủ, chưa có trong git.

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
- Cấu hình lấy từ biến môi trường `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, `AI_API_STYLE`
  (danh sách model dự phòng như bot Telegram). Compose chuyển chúng từ `.env` sẵn có vào
  container Odoo, nên không phải nhập khóa lần nữa.
- Dùng chung khóa nghĩa là dùng chung hạn mức với bot Telegram. Gói miễn phí có giới hạn
  và nhà cung cấp có thể dùng nội dung gửi lên để cải thiện sản phẩm.

## Triển khai và gỡ

1. Đưa `deploy/Caddyfile` và `deploy/docker-compose.web.yml` từ máy chủ vào git.
2. Trong compose, thêm cho dịch vụ Odoo: nối `../odoo-local/addons` vào `/mnt/extra-addons`
   (chỉ đọc) và bốn biến môi trường ở trên.
3. Sao lưu database và filestore.
4. `git pull` trên máy chủ (hai file ở bước 1 đang là file chưa theo dõi, cần xử lý trước khi pull).
5. Tạo lại container Odoo (website gián đoạn ngắn), cài module.
6. Gắn kịch bản vào kênh live chat của website, thử như khách.

Gỡ: bỏ kịch bản khỏi kênh, hoặc gỡ module.

## Kiểm tra

- Test chạy không cần Odoo cho phần khớp mẫu (có dấu, không dấu, câu không khớp).
- Trên website: câu đầu tiên, ba câu liên tiếp, câu ngoài mẫu, trường hợp API lỗi.

## Chưa chắc

- Cơ chế hỏi liên tục mới đọc từ mã nguồn. Các hàm cần ghi đè có trên máy chủ, nhưng chưa chạy thử.
- Chưa gọi thử API AI từ container Odoo.

## Người làm tự quyết

Tên trường, câu chữ của mẫu, cách nhận diện từ khóa.

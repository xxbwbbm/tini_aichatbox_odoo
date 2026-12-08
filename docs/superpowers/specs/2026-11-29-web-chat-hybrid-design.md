# Chat trên website: câu cố định trả lời theo mẫu, câu khác gọi API

Ngày 29/11/2026. Trạng thái: **đã duyệt** 08/12/2026 (bản 2, thay bản module Odoo). Cỡ: thay đổi nhỏ.

## Mục đích

Khách hỏi trong khung chat trên website về những thứ thuộc tiệm: giờ mở cửa, giờ đóng cửa,
gợi ý món, giá, số lượng còn đang bán. Câu cố định được trả lời ngay theo mẫu.
Câu không có mẫu được gửi tới một API AI.

## Mục tiêu, không làm, không được xảy ra

- **Mục tiêu:** khách hỏi nhiều câu liên tiếp; hiểu tiếng Việt có dấu và không dấu;
  giá và số còn lấy trực tiếp từ Odoo.
- **Không làm lần này:** đặt hàng qua chat; sửa mẫu trả lời trên giao diện Odoo; nhớ câu hỏi trước
  khi gọi API; thay đổi hành vi bot Telegram.
- **Không được xảy ra:** lộ doanh thu, lô hàng hay dữ liệu khách hàng; bot tự bịa giá;
  khóa hoặc mật khẩu nằm trong git.

## Ràng buộc

- Theo cấu trúc repo: mã trong `bot/`, test trong `tests/`, chạy bằng Docker Compose trong `deploy/`,
  cấu hình khai báo bằng file mẫu như `.env.example`.
- **Không dùng và không đọc `.env` hiện có.** Bot web có file riêng `.env.web`, tạo từ mẫu
  `.env.web.example`, do chủ hệ thống tự điền. Thiếu file này không được làm hỏng các dịch vụ khác.
- Không cài module vào Odoo và không khởi động lại Odoo.

## Các cách đã cân nhắc

| Cách | Được | Mất |
|---|---|---|
| **1. Dịch vụ riêng trong `bot/` (chọn)** | Bám cấu trúc repo, dùng lại `ai_agent.py` và `odoo_data.py`, không đụng mã Odoo | Cần một tài khoản Odoo riêng kèm mật khẩu; trả lời trễ vài giây; thêm một container |
| 2. Module Odoo trong `odoo-local/addons/` | Trả lời ngay; không cần tài khoản riêng | Phải viết lại phần gọi AI trong Odoo; phải khởi động lại Odoo |
| 3. Chỉ dùng quy tắc tự động của Odoo | Không phải triển khai gì | Không gọi được API bên ngoài, nên không đáp ứng yêu cầu |

Chọn cách 1 theo yêu cầu bám cấu trúc và cấu hình của folder.

## Cách hoạt động

### File

| File | Việc |
|---|---|
| `bot/web_chat.py` (mới) | Vòng lặp: giữ bot online, đọc tin mới của khách, đăng câu trả lời |
| `bot/faq.py` (mới) | Nhận diện câu cố định và dựng câu trả lời; không phụ thuộc mạng |
| `bot/odoo_data.py` | Thêm đăng nhập bằng mật khẩu cho bot web (không cần khóa API) và hàm danh mục công khai: món **đang đăng bán**, giá, số bán được |
| `bot/ai_agent.py` | Dùng lại phần gọi AI (thử lại, model dự phòng, `chat`/`responses`) với lời nhắc riêng cho khách, **không** đưa công cụ của chủ tiệm |
| `tests/test_faq.py` (mới) | Test chạy không cần Odoo và không cần mạng |
| `.env.web.example` (mới), `.gitignore` | Mẫu cấu hình; thêm ngoại lệ `!.env.web.example` vì `.env.*` đang bị bỏ qua |
| `deploy/docker-compose.yml` | Thêm dịch vụ `webchat`, chạy `python bot/web_chat.py`, đọc `.env.web` |

### Cấu hình (`.env.web`)

| Biến | Ý nghĩa |
|---|---|
| `ODOO_URL`, `ODOO_DB` | Như `.env.example`; trong Docker `ODOO_URL=http://odoo:8069` |
| `ODOO_LOGIN` | Tên đăng nhập của tài khoản bot web |
| `ODOO_BOT_PASSWORD` (mới) | Mật khẩu tài khoản đó; một phiên đăng nhập dùng cho cả giữ online, đọc dữ liệu và đăng tin |
| `AI_API_KEY`, `AI_BASE_URL`, `AI_MODEL`, `AI_API_STYLE` | Như `.env.example`; nên dùng khóa riêng để không chung hạn mức với bot Telegram |
| `TIMEZONE` | Như `.env.example` |

### Luồng

1. Bot đăng nhập bằng tài khoản riêng và cứ dưới 60 giây báo cho Odoo là đang online
   (`/websocket/peek_notifications` lần đầu, sau đó `/websocket/update_bus_presence`),
   nhờ vậy khung chat hiện cho khách và cuộc chat được giao cho bot.
2. Khoảng 2 giây một lần, lấy tin mới của khách trong các cuộc live chat mà bot là thành viên.
3. Trả lời: (1) khớp rõ ràng một mẫu, (2) nếu không thì gọi API, (3) API lỗi hoặc chưa cấu hình
   thì báo chưa trả lời được và đưa số điện thoại.
4. Đăng câu trả lời vào cuộc chat dưới dạng văn bản thuần.

Khi khởi động lại, bot chỉ xử lý tin đến sau lúc khởi động.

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

- Gửi đi: quy tắc trả lời, giờ, địa chỉ, danh mục công khai và câu của khách (tối đa 500 ký tự).
- Chờ tối đa 15 giây. Tối đa 10 lần gọi cho mỗi cuộc chat. Hạn mức theo ngày đặt ở nhà cung cấp API.

## Việc chủ hệ thống tự làm

1. Tạo tài khoản Odoo cho bot (vai trò User, Trò chuyện trực tiếp: Người dùng, không bật xác thực
   hai yếu tố) và đặt mật khẩu. Không dùng khóa API vì khóa của tài khoản thường hết hạn sau
   tối đa 90 ngày.
2. Thêm tài khoản đó làm người trực kênh live chat của website.
3. Tạo `.env.web` trên máy chủ và điền giá trị.

## Triển khai và gỡ

1. Đưa `deploy/Caddyfile` và `deploy/docker-compose.web.yml` (mới chỉ có trên máy chủ) vào git.
2. Trên máy chủ: xử lý hai file chưa theo dõi đó, `git pull`.
3. Dựng riêng dịch vụ `webchat` bằng cả hai file compose. Odoo không phải khởi động lại.
4. Hỏi thử như khách.

Gỡ: dừng container `webchat`, bỏ tài khoản bot khỏi kênh.

## Kiểm tra

- Test khớp mẫu: có dấu, không dấu, câu không khớp.
- Trên website: khung chat hiện khi không có người trực, câu đầu tiên, ba câu liên tiếp,
  câu ngoài mẫu, API lỗi, dịch vụ bị dừng.

## Chưa chắc

- Giữ bot online từ bên ngoài mới đọc từ mã nguồn Odoo trên máy phát triển, chưa chạy thử.
  **Thử phần này đầu tiên**; nếu không được thì quay lại bàn cách 2.
- Người dùng nội bộ đọc được sản phẩm và tồn (`stock.quant`); chưa thử số bán được có đòi thêm
  quyền Tồn kho hay không.
- Chưa rõ sau khi dịch vụ dừng, Odoo còn hiện bot online bao lâu.

## Người làm tự quyết

Tên hàm, câu chữ của mẫu, cách nhận diện từ khóa, nhịp hỏi tin mới.

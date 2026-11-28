# Bot Telegram + AI cho Odoo – Bánh ngon Tini

Bot **chỉ đọc** dữ liệu Odoo (không sửa/tạo/xóa) và gửi về Telegram:

- **Báo cáo sáng** (mặc định 07:00): lô hết hạn / sắp hết hạn, thu chi hôm nay, **AI nhận xét** (so với hôm qua, top bán chạy 7 ngày).
- **Hỏi tự do bằng tiếng Việt**, AI tự tra Odoo rồi trả lời, ví dụ:
  - "Tuần này bánh nào bán chạy nhất?"
  - "Từ đầu tháng tới giờ thu chi thế nào?"
  - "Nguyên liệu nào sắp hết hàng (dưới 5)?"
  - "Sữa tươi còn bao nhiêu, có lô nào sắp hết hạn không?"

| Lệnh | Tác dụng |
|---|---|
| `/start` | Hiện Chat ID |
| `/hethan` | Lô hết hạn / sắp hết hạn |
| `/thuchi` | Thu chi hôm nay |
| `/baocao` | Báo cáo đầy đủ + AI nhận xét |
| `/xoa` | Xóa lịch sử hội thoại với AI |

## Cấu trúc

| File | Vai trò |
|---|---|
| `bot.py` | Telegram: nhận lệnh, gửi báo cáo theo giờ |
| `ai_agent.py` | Gọi AI (chuẩn OpenAI-compatible, mặc định DeepSeek) + tool calling |
| `odoo_data.py` | Đọc dữ liệu Odoo (JSON-2 API, dự phòng XML-RPC) – **chỉ đọc** |
| `run_bot.bat` | Bấm đúp để chạy trên Windows |

Công cụ (tool) AI được dùng: `expiring_lots`, `cashflow`, `top_products`, `stock_levels`.
AI **không** có công cụ nào để ghi vào Odoo.

## Cài đặt

1. **Telegram**: @BotFather → `/newbot` → lấy **token**.
2. **Odoo**: ảnh đại diện → Hồ sơ của tôi → Bảo mật tài khoản → **Khóa API mới**.
3. **DeepSeek**: https://platform.deepseek.com → nạp tiền (tài khoản trả trước) → **API keys** → tạo key.
4. Bấm đúp `run_bot.bat` → lần đầu nó mở file `.env` → điền `ODOO_LOGIN`, `ODOO_API_KEY`, `TELEGRAM_BOT_TOKEN`, `AI_API_KEY` → lưu.
5. Chạy lại `run_bot.bat` → nhắn `/start` cho bot → dán Chat ID vào `TELEGRAM_CHAT_ID` → chạy lại.

Kiểm tra không cần Telegram:
```bash
python bot/bot.py test                          # in báo cáo
python bot/bot.py ask "tuần này bán chạy gì"    # hỏi AI trong terminal
```

## Đổi hãng AI
Chỉ sửa 3 dòng trong `.env` (`AI_BASE_URL`, `AI_MODEL`, `AI_API_KEY`) sang bất kỳ dịch vụ nào hỗ trợ chuẩn OpenAI Chat Completions + tool calling.

## Lưu ý khi giao cho khách
- **Dữ liệu gửi cho AI**: số liệu tổng hợp (doanh thu, tên sản phẩm, tồn kho, lô). Không có tên/SĐT/email khách hàng. Vẫn cần khách đồng ý việc gửi số liệu kinh doanh cho nhà cung cấp AI.
- **Chi phí**: tính theo lượng token; đặt hạn mức/số dư nhỏ trên trang DeepSeek và theo dõi tháng đầu.
- **Quyền**: chỉ Chat ID trong `TELEGRAM_CHAT_ID` dùng được bot.
- **Chạy liên tục**: nên chạy trên server cùng Odoo, dùng `ODOO_URL=http://localhost:8069` (link trycloudflare đổi mỗi lần bật lại tunnel).
- Thu chi là số tổng hợp nhanh, không thay thế báo cáo kế toán. AI có thể diễn giải sai – số liệu gốc luôn kiểm tra được bằng `/thuchi`, `/hethan`.

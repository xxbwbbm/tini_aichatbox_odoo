# Bot Bánh ngon Tini: chức năng hiện có

*Cập nhật 12/12/2026.*

Dự án có **hai bot** dùng chung một mã nguồn:

- **Bot Telegram** (mục 1–5): trợ lý quản lý nội bộ cho tiệm **Bánh ngon Tini**. Bot đọc dữ liệu trực tiếp từ Odoo 20 Community và dùng AI (Google Gemini, qua API tương thích OpenAI) để trả lời câu hỏi bằng tiếng Việt.
- **Bot chat trên website** (mục 6): tư vấn khách vãng lai trong khung live chat của website Odoo.

> **Nguyên tắc chung:** bot **chỉ đọc** dữ liệu. Bot không tạo, sửa hay xóa bất kỳ bản ghi nào trong Odoo.

---

## 1. Cách dùng bot

| Nơi chat | Cách gọi bot |
|---|---|
| Chat riêng với bot | Nhắn bình thường, bot trả lời mọi tin nhắn |
| Nhóm Telegram | Gõ lệnh `/...`, **tag** `@banhngottini_bot`, hoặc **trả lời (reply)** một tin nhắn của bot |

- Bot chỉ phục vụ các chat nằm trong danh sách được cấp quyền (`TELEGRAM_CHAT_ID`). Chat lạ nhận được thông báo "⛔ Chat này chưa được cấp quyền".
- Lệnh `/start` dùng được ở mọi chat. Lệnh này hiện **Chat ID** để quản trị viên thêm chat vào danh sách cấp quyền.

---

## 2. Lệnh nhanh (không cần AI)

| Lệnh | Bot trả về |
|---|---|
| `/start` | Chat ID của cuộc trò chuyện và hướng dẫn sử dụng |
| `/hethan` | Các lô hàng **đã hết hạn** hoặc **sắp hết hạn** trong N ngày tới (mặc định 3 ngày), kèm số lượng tồn và số ngày còn lại. Nhóm nào có hơn 8 lô thì gom **mỗi sản phẩm một dòng** (số lô, tổng SL, quá hạn lâu nhất); có lô đã hết hạn thì cuối tin nhắc **xuất hủy (scrap)** |
| `/thuchi` | Thu chi **hôm nay**: thu POS, thu hóa đơn bán, chi hóa đơn mua và chênh lệch |
| `/baocao` | Báo cáo đầy đủ: hạn sử dụng, thu chi hôm nay và **nhận xét của AI** |
| `/xoa` | Xóa lịch sử hội thoại với AI trong chat hiện tại |

---

## 3. Báo cáo tự động mỗi sáng

- Bot tự gửi **báo cáo hằng ngày** lúc `DAILY_REPORT_TIME` (mặc định **07:00**, giờ Việt Nam) tới tất cả các chat được cấp quyền.
- Báo cáo gồm:
  - lô hết hạn / sắp hết hạn;
  - thu chi hôm nay;
  - **AI nhận xét** tối đa 3 ý: so sánh với hôm qua, nhìn xu hướng sản phẩm bán chạy 7 ngày, gợi ý việc nên làm trong ngày.

---

## 4. Hỏi đáp tự do bằng AI

Ngoài các lệnh ở mục 2, mọi tin nhắn khác được chuyển cho AI. AI tự chọn **công cụ (tool)** phù hợp để lấy số liệu thật từ Odoo, sau đó trả lời. Một câu hỏi có thể cần nhiều công cụ cùng lúc.

### 4.1. Các công cụ AI dùng được

| Nhóm | Công cụ | AI tra cứu được gì | Ví dụ câu hỏi |
|---|---|---|---|
| Kho | `stock_levels` | Tồn kho hiện tại của sản phẩm hoặc nguyên liệu, lọc theo tên hoặc theo ngưỡng "sắp hết" | *"Sữa tươi còn bao nhiêu?"*, *"Nguyên liệu nào còn dưới 5?"* |
| Kho | `expiring_lots` | Lô đã hết hạn hoặc sắp hết hạn trong N ngày | *"Trong 7 ngày tới lô nào hết hạn?"* |
| Tài chính | `cashflow` | Tổng thu (POS + hóa đơn bán) và tổng chi (hóa đơn mua) theo khoảng ngày | *"Thu chi tháng này thế nào?"* |
| Bán hàng | `top_products` | Sản phẩm bán chạy theo doanh thu và số lượng (POS + đơn bán) | *"Top 5 bánh bán chạy tuần này?"* |
| Đơn hàng | `list_orders` | Danh sách đơn kèm **trạng thái**, có đếm số đơn theo từng trạng thái. Gồm: đơn bán/báo giá, đơn POS, đơn mua nhà cung cấp, lệnh sản xuất | *"Báo giá nào chưa xác nhận?"*, *"Lệnh sản xuất nào đang làm?"*, *"Đơn mua nào chưa nhận hàng?"* |
| Đơn hàng | `order_detail` | Chi tiết một chứng từ theo mã: trạng thái, khách hàng, tổng tiền, từng dòng sản phẩm; với đơn bán có thêm **nguồn kênh** (Zalo, Facebook…) và **tham chiếu khách hàng** (mã hội thoại) | *"Chi tiết đơn S00012"*, *"Lệnh WH/MO/00016 dùng nguyên liệu gì?"* |
| Đơn hàng | `refunds` | Đơn **hoàn/trả**: hoàn tiền tại POS, hóa đơn hoàn tiền (credit note), phiếu trả hàng trong kho | *"Tháng này có đơn hoàn nào?"* |
| Sản phẩm | `menu` | Menu đang bán **tại quầy (POS)** và **trên website**: giá, nhóm hàng, tồn kho | *"Menu POS có gì?"*, *"Bánh nào đang bán online?"* |
| Chăm sóc khách hàng | `complaints` | Hồ sơ **khiếu nại / phản hồi sau bán** trong CRM của đội Chăm sóc khách hàng: tiêu đề, khách, giai đoạn xử lý, người phụ trách, ngày tạo, nội dung tóm tắt. Mặc định chỉ lấy hồ sơ chưa đóng | *"Có khiếu nại nào đang xử lý không?"*, *"Khiếu nại của khách Lan tới đâu rồi?"* |
| Khách hàng | `customer_info` | Tìm khách theo tên/SĐT/email: **hạng thành viên**, **điểm tích lũy**, số đơn, tổng chi tiêu, lần mua gần nhất | *"Khách Lan hạng gì, bao nhiêu điểm?"* |

### 4.2. Trạng thái hiển thị bằng tiếng Việt

| Loại | Trạng thái |
|---|---|
| Đơn bán | Báo giá · Đã gửi báo giá · Đã xác nhận · Đã khóa · Đã hủy, kèm **giao hàng** (Chưa giao / Đang giao / Giao một phần / Đã giao đủ) và **xuất hóa đơn** (Chờ xuất / Đã xuất hóa đơn) |
| Đơn POS | Chưa thanh toán · Đã thanh toán · Đã vào sổ · Đã xuất hóa đơn · Đã hủy |
| Đơn mua | Yêu cầu báo giá · Đã gửi yêu cầu · Chờ duyệt · Đã đặt mua · Đã khóa · Đã hủy, kèm **nhận hàng** (Chưa nhận / Nhận một phần / Đã nhận đủ) |
| Lệnh sản xuất | Nháp · Đã xác nhận · Đang sản xuất · Chờ đóng · Hoàn thành · Đã hủy |
| Hóa đơn | Nháp · Đã vào sổ · Đã hủy, kèm **thanh toán** (Chưa / Một phần / Đang thanh toán / Đã thanh toán) |

### 4.3. Những việc AI làm thêm trong cuộc trò chuyện

- **Phân tích và tính nhanh**: chênh lệch thu chi, so sánh giữa các kỳ, tỷ lệ doanh thu, dựa trên số liệu từ công cụ.
- **Gợi ý hành động**: ưu tiên bán lô sắp hết hạn, nhắc nhập thêm hàng khi tồn thấp...
- **Soạn nội dung**: tin nhắn thông báo, nội dung quảng cáo ngắn, danh sách việc cho nhân viên.
- **Nhớ ngữ cảnh**: AI nhớ khoảng 10 tin nhắn gần nhất **trong mỗi chat**, nên hiểu được câu hỏi nối tiếp như *"còn tuần trước thì sao?"*. Lịch sử bị xóa khi gõ `/xoa` hoặc khi bot khởi động lại.

---

## 5. Giới hạn và an toàn

| Nội dung | Chi tiết |
|---|---|
| Chỉ đọc | Không có công cụ ghi. AI không tạo đơn, không sửa giá, không xóa dữ liệu |
| Không bịa số | AI được yêu cầu chỉ dùng số liệu lấy từ công cụ. Nếu không có dữ liệu thì AI nói rõ. Với thông tin không có công cụ nào đọc được (ví dụ chênh lệch tiền mặt khi đóng ca POS), AI phải nói là không truy cập được, không được kết luận "không có" |
| Dữ liệu khách hàng | `customer_info` dùng SĐT/email **chỉ để tìm kiếm**, không gửi cho AI. AI chỉ nhận tên, hạng, điểm và thống kê đơn |
| Giới hạn kết quả | Mỗi lần tra tối đa khoảng 20 đơn mỗi loại hoặc 40 sản phẩm. Danh sách dài được tóm tắt |
| Tin nhắn dài | Tin dài hơn giới hạn 4.096 ký tự của Telegram được tách thành nhiều tin **theo dòng**, không cắt ngang định dạng |
| Không gửi file | Bot chỉ trả lời bằng tin nhắn văn bản, chưa xuất được file (.md, .xlsx, .pdf) |
| Độ trễ | Câu hỏi cần tra cứu thường mất vài giây đến khoảng 20 giây |
| Hạn mức AI | Dùng gói miễn phí của Gemini, có giới hạn số lần gọi mỗi phút và mỗi ngày. Khi model chính quá tải, bot tự chuyển sang model dự phòng (model quá tải bị bỏ qua 10 phút) |

---

## 6. Bot chat trên website

Bot đăng nhập Odoo bằng một **tài khoản nhân viên trực chat** riêng và luôn giữ trạng thái *online*, nên khung **live chat** hiện cho khách truy cập website. Mỗi tin nhắn của khách được trả lời theo thứ tự:

1. **Câu trả lời cố định** (không cần AI) khi câu hỏi rõ ràng: giờ mở cửa, địa chỉ, số điện thoại; giá và còn hàng của một món; gợi ý món theo ngân sách (ví dụ *"tầm 100k mua gì?"*).
2. **AI** khi câu hỏi phức tạp hơn. AI chỉ được dùng danh sách món đang bán (tên, giá, còn hàng), trả lời tối đa 4 câu, không bịa giá hay khuyến mãi.
3. **Câu dự phòng** mời khách gọi số điện thoại của tiệm khi không trả lời được.

| Nội dung | Chi tiết |
|---|---|
| Dữ liệu món | Chỉ các món **đã đăng trên website**. Tên món bỏ mã nội bộ (`[FP-...]`). Món nhiều cỡ hiện khoảng giá *"(tùy cỡ)"* |
| Còn hàng | Tính như website: tồn ở kho nội bộ trừ hàng đã giữ, **bỏ qua lô đã hết hạn** |
| Phạm vi | Chỉ trả lời về tiệm và các món; thành phần, dị ứng, đặt bánh riêng, giao hàng, khiếu nại → mời khách gọi điện |
| Giới hạn | Tối đa 10 lần gọi AI mỗi cuộc chat, mỗi câu hỏi tối đa 500 ký tự |
| Chỉ đọc | Bot chỉ đọc menu, tồn kho và đăng tin trả lời trong cuộc chat |

---

## 7. Hạ tầng (tham khảo)

- Odoo, PostgreSQL, bot Telegram và bot chat website chạy bằng Docker trên máy ảo Azure (Indonesia Central), chạy 24/7.
- Web Odoo: `https://banhngontini.indonesiacentral.cloudapp.azure.com`
- Mã nguồn: https://github.com/xxbwbbm/tini_aichatbox_odoo

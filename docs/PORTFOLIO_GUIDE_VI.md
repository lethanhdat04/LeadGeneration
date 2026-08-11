# Hướng dẫn portfolio — SignalForge

Tài liệu này giúp bạn hiểu dự án, trình bày trong portfolio và demo với khách hàng hoặc nhà tuyển dụng.

## 1. Cách giới thiệu dự án trong 30 giây

> SignalForge là hệ thống tự động hóa quy trình outbound B2B. Người dùng nhập chân dung khách hàng lý tưởng (ICP), hệ thống tìm lead, làm giàu dữ liệu liên hệ, dùng AI chấm điểm mức độ phù hợp, tạo ba email cá nhân hóa và đưa kết quả vào dashboard để con người duyệt trước khi gửi. Toàn bộ pipeline có theo dõi trạng thái, chi phí token, retry, logging và chế độ demo không cần API key.

Điểm quan trọng: đây không chỉ là một giao diện gọi AI. Dự án thể hiện cách xây một workflow nhiều bước có trạng thái, dữ liệu bền vững, tích hợp dịch vụ ngoài, kiểm thử và đường chạy demo an toàn.

## 2. Bài toán dự án giải quyết

Một đội sales nhỏ thường phải ghép nhiều công cụ:

1. Tìm đúng người trên LinkedIn.
2. Tra email và dữ liệu doanh nghiệp.
3. Đánh giá lead nào đáng tiếp cận.
4. Viết email riêng cho từng người.
5. Theo dõi lead đã duyệt hoặc đã gửi.

Quy trình thủ công tốn thời gian, khó kiểm soát chất lượng và không đo được chi phí AI. SignalForge gom toàn bộ quy trình vào một pipeline có thể quan sát và kiểm thử.

## 3. Luồng xử lý

```text
ICP trên dashboard
      ↓
FastAPI tạo campaign
      ↓
Apify tìm lead → PostgreSQL lưu raw_leads
      ↓
Apollo làm giàu → PostgreSQL lưu enriched_leads
      ↓
Claude chấm điểm 1–10 + reasoning + hooks
      ↓
Lead có điểm ≥7 → Claude viết 3 email
      ↓
Dashboard cho người dùng duyệt → approved → sent
      ↓
Xuất CSV / thông báo Slack / thống kê chi phí
```

Mỗi campaign đi qua các trạng thái:

`pending → scraping → enriching → qualifying → drafting → complete`

Nếu một bước gặp lỗi, campaign chuyển sang `failed` và lưu lý do. Dashboard chỉ polling khi còn campaign đang chạy.

## 4. Các thành phần chính

### Backend — FastAPI

- Cung cấp API tạo và xem campaign.
- Lọc lead theo campaign, điểm và trạng thái.
- Chặn chuyển trạng thái sai: chỉ cho phép `ready_for_review → approved → sent`.
- Xuất CSV theo bộ lọc hoặc một lead cụ thể, gồm đủ ba email nháp.
- Trả thống kê token và chi phí theo campaign.
- Đóng ứng dụng an toàn bằng cách chờ hoặc hủy các task còn chạy trước khi ngắt PostgreSQL.

### Pipeline worker

`Pipeline.run()` điều phối năm giai đoạn. Các tác vụ I/O theo từng lead chạy đồng thời bằng `asyncio.gather`; số request Claude đồng thời được giới hạn bằng semaphore. Tất cả tích hợp ngoài nằm sau service class để có thể thay nhà cung cấp mà không viết lại orchestrator.

### PostgreSQL

Dữ liệu được tách theo vòng đời:

- `campaigns`: ICP, trạng thái và thống kê của một lần chạy.
- `raw_leads`: dữ liệu gốc từ scraper.
- `enriched_leads`: email, điện thoại và firmographic từ Apollo.
- `leads`: bản ghi CRM cuối cùng, điểm, reasoning, hooks và email drafts.
- `usage_events`: token và chi phí của từng lần gọi AI.

Các phản hồi gốc được giữ trong JSONB. Nếu sau này cần một trường từng bị bỏ qua, có thể backfill từ dữ liệu cũ mà không gọi lại API.

### Dashboard — Next.js

- Tạo campaign bằng form ICP.
- Hiển thị tiến độ sáu bước và tự cập nhật khi pipeline đang chạy.
- Theo dõi số lead, số lead đạt chuẩn, số draft, điểm trung bình và chi phí AI.
- Lọc review queue và xem phân phối điểm.
- Xem reasoning, personalization hooks và so sánh ba email.
- Copy draft, duyệt lead, đánh dấu đã gửi và xuất CSV.
- Có loading, empty, error và success state để demo ổn định.

## 5. Chế độ demo hoạt động như thế nào

`DEMO_MODE=true` thay các dịch vụ trả phí bằng dữ liệu xác định trước:

- Scraper đọc fixture và sinh thêm lead bằng Faker khi cần.
- Enrichment tạo email và firmographic giả lập nhưng hợp lý.
- Qualification sử dụng heuristic cố định để tạo cả lead mạnh và lead yếu.
- Email writer tạo ba biến thể dưới 100 từ và bám vào personalization hooks.
- Slack tự bỏ qua khi không có webhook.

Vì đường chạy demo vẫn dùng cùng orchestrator, model và repository interface, nó chứng minh luồng sản phẩm mà không tiêu tiền hoặc làm lộ secret.

## 6. Vì sao lựa chọn công nghệ này

- **FastAPI + Pydantic:** API typed, validate input rõ ràng và phù hợp với async I/O.
- **asyncpg:** truy cập PostgreSQL không chặn event loop và kiểm soát SQL trực tiếp.
- **PostgreSQL + JSONB:** vừa có cấu trúc CRM vừa giữ được payload linh hoạt của vendor.
- **Claude tool use:** đầu ra qualification có schema thay vì parse JSON tự do dễ lỗi.
- **Next.js + TypeScript:** dashboard typed, responsive và dễ triển khai độc lập.
- **Docker Compose:** đưa PostgreSQL và môi trường demo về một lệnh.
- **pytest + Ruff + mypy:** kiểm tra hành vi, style và type ở backend.

## 7. Chất lượng hiện tại

- 40 bài kiểm thử backend đều vượt qua.
- 76% statement coverage; pipeline orchestrator đạt 93%.
- Ruff và mypy strict đều vượt qua.
- Dashboard vượt qua TypeScript check và production build.
- CORS dùng allow-list từ môi trường.
- Dữ liệu form được trim, loại trùng và từ chối giá trị rỗng.
- Git không chứa secret; `.env.example` là nguồn cấu hình mẫu.

## 8. Cách chạy demo

Yêu cầu: Docker, GNU Make, Bash/WSL, Python 3.11+ và Node.js 18.17–22.

```bash
make demo
```

Sau khi hoàn tất:

- Dashboard: `http://localhost:3000`
- API: `http://localhost:8000`
- OpenAPI: `http://localhost:8000/docs`

Nhấn `Ctrl-C` để dừng và tắt container demo.

## 9. Kịch bản video demo 3 phút

### 0:00–0:30 — Nêu vấn đề

“Outbound B2B thường phải ghép scraper, data provider, AI và spreadsheet. SignalForge biến toàn bộ quy trình đó thành một pipeline có trạng thái và bước human review.”

### 0:30–1:05 — Tạo campaign

1. Nhấn **New campaign**.
2. Cho xem role, industry, geography, buying signals và lead target.
3. Nhấn **Launch campaign**.
4. Chỉ vào progress bar đang chuyển từ Find sang Enrich, Score và Draft.

### 1:05–1:50 — Review lead

1. Chỉ vào score distribution và cost telemetry.
2. Lọc `min score = 7` hoặc trạng thái `ready for review`.
3. Mở một lead.
4. Giải thích reasoning, hooks và ba hướng email.
5. Copy một email và nhấn **Approve lead**.

### 1:50–2:20 — Workflow và export

1. Giải thích trạng thái chỉ đi từ ready → approved → sent.
2. Xuất riêng lead hoặc xuất view đang lọc.
3. Nói rõ CSV chứa đủ ba draft để đưa sang CRM.

### 2:20–3:00 — Kỹ thuật

“Backend dùng FastAPI async, PostgreSQL và service adapter cho Apify/Apollo/Claude. Mọi call AI có token-cost telemetry, retry và concurrency limit. Demo chạy hoàn toàn bằng fixture nhưng vẫn đi qua cùng pipeline. Repo hiện có 40 tests, 76% coverage, strict typing và production build đã được xác minh.”

## 10. Những điểm nên nhấn mạnh khi phỏng vấn

### “Tại sao không gọi tất cả API trực tiếp từ frontend?”

Secret và logic workflow phải ở server. Backend cũng cần lưu trạng thái giữa các bước, retry, giới hạn concurrency và ghi telemetry.

### “Tại sao giữ raw payload?”

Schema của vendor thay đổi và đôi khi dữ liệu cần thiết đã có trong response nhưng chưa được map. Giữ JSONB giúp backfill mà không trả thêm chi phí API.

### “Tại sao chưa dùng Celery hoặc queue?”

Quy mô mục tiêu là demo/freelancer với campaign nhỏ. In-process task giảm hạ tầng và vẫn có graceful shutdown. Khi volume tăng, `Pipeline.run(db, campaign)` có thể được gọi từ worker riêng mà không phải viết lại business logic.

### “AI có tự gửi email không?”

Không. Thiết kế cố ý có human-in-the-loop. AI tạo reasoning và draft; người dùng phải duyệt trước khi trạng thái có thể chuyển sang sent.

## 11. Giới hạn được thừa nhận

- Background task nằm trong process API, chưa phải durable queue.
- Chưa có authentication hoặc phân quyền nhiều workspace.
- Chưa có deduplication giữa các campaign.
- Chưa xác minh deliverability của email.
- Dashboard dùng polling thay vì SSE/WebSocket.
- Chưa tích hợp gửi email thật hoặc CRM thật.

Đây là các ranh giới có chủ đích, không nên che giấu trong phỏng vấn. Chúng cho thấy bạn hiểu sự khác nhau giữa portfolio MVP và hệ thống production ở quy mô lớn.

## 12. Roadmap hợp lý nếu phát triển tiếp

1. Tách worker bằng Redis Streams, SQS hoặc RQ.
2. Thêm authentication, workspace và role-based access.
3. Deduplicate theo email/LinkedIn và đồng bộ HubSpot/Salesforce.
4. Thêm email verification và suppression list.
5. Thêm SSE cho tiến độ và retry từng lead.
6. Đo conversion để hiệu chỉnh qualification score và prompt.

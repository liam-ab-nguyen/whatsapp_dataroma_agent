# WhatsApp → Dataroma → Claude → WhatsApp Agent

Gửi mã cổ phiếu (ticker) qua WhatsApp → agent lấy dữ liệu superinvestor từ Dataroma.com →
Claude phân tích và trả về báo cáo tiếng Việt, ngay trên WhatsApp.

## Kiến trúc

```
Bạn (WhatsApp, gửi ticker vd "AAPL") 
    → Twilio WhatsApp Sandbox 
    → Flask webhook (app.py, chạy trên máy bạn, mở ra internet qua ngrok)
        → scraper.py         (mã cổ phiếu -> dữ liệu Dataroma)
        → analyzer.py        (dữ liệu -> báo cáo tiếng Việt, qua Claude API)
    → Twilio gửi báo cáo lại cho bạn qua WhatsApp
```

## Bước 1 — Cài đặt

```bash
cd whatsapp_dataroma_agent
python -m venv .venv
.venv\Scripts\activate        # Windows
# source .venv/bin/activate   # Mac/Linux

pip install -r requirements.txt
```

## Bước 2 — Lấy API keys

**Anthropic (Claude) API key:**
1. Vào https://console.anthropic.com/settings/keys
2. Tạo key mới, copy lại.

**Twilio WhatsApp Sandbox (miễn phí, dùng để test):**
1. Tạo tài khoản tại https://www.twilio.com/try-twilio
2. Vào Console → Messaging → Try it out → Send a WhatsApp message
3. Làm theo hướng dẫn: bạn sẽ nhắn một mã (vd "join xxx-yyy") từ WhatsApp của bạn
   đến số Twilio Sandbox để kích hoạt (kết nối này cần làm lại mỗi ~3 ngày với sandbox free).
4. Copy: Account SID, Auth Token (ở trang chính Console), và số Sandbox (dạng whatsapp:+1415...)

> Lưu ý: Sandbox chỉ dùng để bạn tự test. Khi muốn dùng thật/nhiều người dùng,
> cần đăng ký WhatsApp Business qua Twilio hoặc Meta Cloud API trực tiếp (cần xác minh doanh nghiệp).

## Bước 3 — Cấu hình

```bash
cp .env.example .env
```
Mở `.env` và điền `ANTHROPIC_API_KEY`, `TWILIO_ACCOUNT_SID`, `TWILIO_AUTH_TOKEN`,
`TWILIO_WHATSAPP_FROM`.

## Bước 4 — Chạy server

```bash
python app.py
```
Server chạy tại `http://localhost:5000`.

## Bước 5 — Mở ra internet bằng ngrok (để Twilio gọi được vào máy bạn)

1. Cài ngrok: https://ngrok.com/download
2. Chạy:
   ```bash
   ngrok http 5000
   ```
3. Copy URL dạng `https://xxxx.ngrok-free.app`

## Bước 6 — Trỏ webhook Twilio về server của bạn

1. Vào Twilio Console → Messaging → Try it out → WhatsApp Sandbox Settings
2. Ở ô "WHEN A MESSAGE COMES IN", dán: `https://xxxx.ngrok-free.app/whatsapp`
3. Method: HTTP POST
4. Save

## Bước 7 — Dùng thử

Nhắn tin WhatsApp đến số Twilio Sandbox của bạn, gửi mã cổ phiếu, ví dụ:
```
AAPL
```
hoặc
```
nvda
```
(chữ hoa/thường đều được, agent tự chuẩn hoá)

Agent sẽ trả lời ngay "Đang phân tích...", sau đó gửi báo cáo tiếng Việt trong khoảng 5-15 giây.

## Chạy 24/7 trên máy bạn

Vì bạn muốn chạy trên máy/server riêng liên tục:
- Windows: dùng Task Scheduler để tự khởi động `python app.py` khi máy bật,
  hoặc chạy trong một cửa sổ terminal luôn mở / dùng `pm2` (cần Node.js) để giữ tiến trình sống.
- ngrok free sẽ đổi URL mỗi lần restart — nếu bạn để máy chạy liên tục không tắt thì URL giữ nguyên.
  Muốn URL cố định vĩnh viễn, cần gói ngrok trả phí (có domain cố định) hoặc host lên VPS/Cloud thật.
- Máy phải luôn bật + có internet, và ngrok/app.py phải luôn chạy — nếu tắt máy, WhatsApp sẽ không phản hồi.

## Giới hạn cần biết

- **Dataroma chỉ có dữ liệu công ty được ít nhất 1 "superinvestor" nắm giữ.** Công ty nhỏ,
  không nổi tiếng sẽ không có dữ liệu — agent sẽ báo lỗi rõ ràng thay vì bịa số liệu.
- **Dữ liệu 13F có độ trễ** (thường công bố ~45 ngày sau khi quý kết thúc) — đây là hạn chế
  của chính Dataroma/SEC, không phải lỗi của agent.
- Agent chỉ nhận mã ticker (vd AAPL, NVDA), không nhận tên công ty đầy đủ nữa —
  đơn giản hơn và tránh việc match sai công ty.
- Twilio WhatsApp Sandbox miễn phí giới hạn: chỉ số bạn đã "join" mới nhắn được, và cần
  re-join mỗi vài ngày. Dùng ổn định lâu dài nên nâng cấp lên Twilio WhatsApp Business số riêng.

## Kiểm tra từng phần riêng (debug)

```bash
python scraper.py         # test lấy dữ liệu Dataroma (in ra JSON cho AAPL)
python analyzer.py        # test toàn bộ: lấy dữ liệu AAPL + tạo báo cáo tiếng Việt
```

# Zalo → Dataroma → Claude → Zalo Agent

Gửi mã cổ phiếu (ticker) qua Zalo → agent lấy dữ liệu superinvestor từ Dataroma.com →
Claude phân tích và trả về báo cáo tiếng Việt, ngay trên Zalo.

## Kiến trúc

```
Bạn (Zalo, gửi ticker vd "AAPL") 
    → Zalo Official Account (OA) 
    → Flask webhook (app.py, chạy trên máy bạn, mở ra internet qua ngrok)
        → scraper.py         (mã cổ phiếu -> dữ liệu Dataroma)
        → analyzer.py        (dữ liệu -> báo cáo tiếng Việt, qua Claude API)
    → zalo.py gửi báo cáo lại cho bạn qua Zalo OA API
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

**Zalo Official Account (OA) + App:**
1. Tạo/xác minh một Zalo OA tại https://oa.zalo.me (nếu chưa có).
2. Vào https://developers.zalo.me, tạo một App mới, liên kết App với OA ở trên.
   Copy lại **App ID** và **App Secret Key** (mục Cài đặt/General settings của App).
3. Lấy access token + refresh token ban đầu bằng luồng OAuth authorization code:
   - Vào App → Cài đặt OA → điền **Callback URL** (tạm thời có thể dùng URL ngrok của bạn).
   - Mở link cấp quyền theo hướng dẫn của Zalo, đăng nhập bằng tài khoản quản trị OA,
     đồng ý cấp quyền → Zalo redirect về Callback URL kèm `?code=...`.
   - Copy `code` đó, gọi POST đến `https://oauth.zaloapp.com/v4/oa/access_token` với
     header `secret_key: <App Secret>` và body `app_id`, `code`, `grant_type=authorization_code`
     để đổi lấy `access_token` + `refresh_token`.
   - (Cách nhanh hơn để test: dùng **API Explorer** trong developers.zalo.me → Tools →
     chọn OA → tick "Allow the application to manage Official Account" → copy token.)
4. Access token chỉ sống ~1 giờ; `zalo.py` tự động refresh bằng refresh token và lưu
   token mới vào file `.zalo_tokens.json` (đã gitignore) — bạn chỉ cần điền token
   **ban đầu** vào `.env`.

> Lưu ý: Zalo OA API chỉ cho gửi tin nhắn "customer service" tự do trong một khoảng
> thời gian sau khi người dùng chủ động nhắn cho OA (tương tự quy tắc 24h của WhatsApp).
> Muốn gửi ngoài khoảng đó (vd chủ động nhắn trước) cần dùng Zalo ZNS với template
> đã được Zalo duyệt.

## Bước 3 — Cấu hình

```bash
cp .env.example .env
```
Mở `.env` và điền `ANTHROPIC_API_KEY`, `ZALO_APP_ID`, `ZALO_APP_SECRET`,
`ZALO_OA_ACCESS_TOKEN`, `ZALO_OA_REFRESH_TOKEN`.

## Bước 4 — Chạy server

```bash
python app.py
```
Server chạy tại `http://localhost:5000`.

## Bước 5 — Mở ra internet bằng ngrok (để Zalo gọi được vào máy bạn)

1. Cài ngrok: https://ngrok.com/download
2. Chạy:
   ```bash
   ngrok http 5000
   ```
3. Copy URL dạng `https://xxxx.ngrok-free.app`

## Bước 6 — Trỏ webhook Zalo OA về server của bạn

1. Vào https://developers.zalo.me → App của bạn → Cài đặt Webhook (hoặc trang quản trị OA)
2. Ở ô URL nhận webhook, dán: `https://xxxx.ngrok-free.app/zalo`
3. Đảm bảo App đã được cấp quyền nhận sự kiện "Người dùng gửi tin nhắn"
   (`user_send_text`) cho OA của bạn.
4. Save

## Bước 7 — Dùng thử

Nhắn tin Zalo đến OA của bạn, gửi mã cổ phiếu, ví dụ:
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
  Mỗi lần URL đổi, nhớ cập nhật lại webhook URL trong Zalo App settings (Bước 6).
- Máy phải luôn bật + có internet, và ngrok/app.py phải luôn chạy — nếu tắt máy, Zalo sẽ không phản hồi.

## Giới hạn cần biết

- **Dataroma chỉ có dữ liệu công ty được ít nhất 1 "superinvestor" nắm giữ.** Công ty nhỏ,
  không nổi tiếng sẽ không có dữ liệu — agent sẽ báo lỗi rõ ràng thay vì bịa số liệu.
- **Dữ liệu 13F có độ trễ** (thường công bố ~45 ngày sau khi quý kết thúc) — đây là hạn chế
  của chính Dataroma/SEC, không phải lỗi của agent.
- Agent chỉ nhận mã ticker (vd AAPL, NVDA), không nhận tên công ty đầy đủ nữa —
  đơn giản hơn và tránh việc match sai công ty.
- Zalo OA chỉ cho gửi tin nhắn tự do ("customer service") trong một khoảng thời gian
  sau khi người dùng chủ động nhắn — nếu quá lâu không tương tác, cần dùng Zalo ZNS
  (template đã duyệt) để nhắn trước, agent hiện chưa hỗ trợ việc này.
- Access token của OA hết hạn sau ~1 giờ và refresh token đổi mới mỗi lần refresh —
  `zalo.py` tự xử lý việc này, nhưng nếu bạn xoá `.zalo_tokens.json` hoặc refresh token
  hết hạn hẳn (~3 tháng không dùng), bạn cần lấy lại token ban đầu theo Bước 2.

## Kiểm tra từng phần riêng (debug)

```bash
python scraper.py         # test lấy dữ liệu Dataroma (in ra JSON cho AAPL)
python analyzer.py        # test toàn bộ: lấy dữ liệu AAPL + tạo báo cáo tiếng Việt
```

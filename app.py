"""
Zalo OA -> Dataroma -> Claude -> Zalo OA agent.

Flow:
  1. User sends a Zalo message with a stock ticker (e.g. AAPL, NVDA) to your
     Zalo Official Account (OA).
  2. Zalo POSTs a webhook event to this Flask server (via the /zalo webhook)
     whenever the user sends a text message.
  3. We verify the webhook signature, immediately reply "Đang phân tích..."
     via the Zalo send-message API so the user knows it's working (because
     scraping + Claude can take 5-15 seconds), then do the real work in a
     background thread and send the final report as a separate outbound
     Zalo message.
  4. Pipeline: parse ticker -> scrape Dataroma -> Claude generates
     Vietnamese report -> send back over Zalo.

Run:
    python app.py
Then expose it with ngrok and point your Zalo OA webhook URL at
    https://<your-ngrok-domain>/zalo

Note: Zalo OA only allows free-form "customer service" messages within the
window opened by the user's own message (similar to WhatsApp's 24h session
rule) - see README for details and limitations.
"""

import os
import threading
import traceback

from flask import Flask, request, abort
from dotenv import load_dotenv

from scraper import get_dataroma_data, DataromaError
from analyzer import generate_report
import zalo

load_dotenv()

app = Flask(__name__)


def extract_ticker(raw_text: str) -> str:
    """Clean up user input into a bare ticker symbol, e.g. 'aapl' / '$AAPL' / 'AAPL' -> 'AAPL'."""
    ticker = raw_text.strip().upper().lstrip("$")
    return ticker


def process_request(user_message: str, user_id: str):
    """Runs the full pipeline in a background thread and sends the result back."""
    ticker = extract_ticker(user_message)

    if not ticker or not ticker.replace(".", "").isalpha() or len(ticker) > 6:
        zalo.send_text_message(
            user_id,
            f"\"{user_message}\" không giống mã cổ phiếu hợp lệ. "
            "Gửi mã ticker thôi nhé, ví dụ: AAPL, NVDA, MSFT."
        )
        return

    try:
        try:
            data = get_dataroma_data(ticker)
        except DataromaError as e:
            zalo.send_text_message(
                user_id,
                f"Không lấy được dữ liệu cho mã {ticker} từ Dataroma:\n{e}\n\n"
                "Có thể mã này không được superinvestor nào nắm giữ, hoặc bạn gõ sai mã."
            )
            return

        report = generate_report(data)
        zalo.send_text_message(user_id, report)

    except Exception as e:
        traceback.print_exc()
        try:
            zalo.send_text_message(
                user_id,
                f"Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu: {e}"
            )
        except Exception:
            traceback.print_exc()


@app.route("/zalo", methods=["POST"])
def zalo_webhook():
    raw_body = request.get_data()
    event = request.get_json(silent=True) or {}
    timestamp = str(event.get("timestamp", ""))
    signature = request.headers.get("X-ZEvent-Signature", "")

    if not zalo.verify_webhook_signature(raw_body, timestamp, signature):
        abort(403)

    if event.get("event_name") != "user_send_text":
        return "OK"

    user_id = event.get("sender", {}).get("id", "")
    incoming_msg = event.get("message", {}).get("text", "").strip()

    if not user_id or not incoming_msg:
        return "OK"

    # Immediate acknowledgement (fast, so the user knows it's working)
    zalo.send_text_message(
        user_id,
        f"🔎 Đang phân tích mã \"{incoming_msg.upper()}\" trên Dataroma, chờ mình chút nhé..."
    )

    # Do the slow work (network calls + LLM) in the background, reply async
    thread = threading.Thread(target=process_request, args=(incoming_msg, user_id))
    thread.start()

    return "OK"


@app.route("/", methods=["GET"])
def health_check():
    return "Zalo Dataroma Agent is running."


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)

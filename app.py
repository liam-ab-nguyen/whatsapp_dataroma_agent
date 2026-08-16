"""
WhatsApp -> Dataroma -> Claude -> WhatsApp agent.

Flow:
  1. User sends a WhatsApp message with a company name to your Twilio WhatsApp number.
  2. Twilio POSTs the message to this Flask server (via the /whatsapp webhook).
  3. We immediately reply "Đang phân tích..." so the user knows it's working
     (because scraping + Claude can take 5-15 seconds, longer than Twilio's webhook timeout
     comfort zone), then do the real work in a background thread and send the final
     report as a separate outbound WhatsApp message via the Twilio REST API.
  4. Pipeline: resolve company name -> ticker (Yahoo Finance) -> scrape Dataroma ->
     Claude generates Vietnamese report -> send back over WhatsApp.

Run:
    python app.py
Then expose it with ngrok and point your Twilio WhatsApp Sandbox webhook at
    https://<your-ngrok-domain>/whatsapp
"""

import os
import threading
import traceback

from flask import Flask, request
from twilio.twiml.messaging_response import MessagingResponse
from twilio.rest import Client
from dotenv import load_dotenv

from scraper import get_dataroma_data, DataromaError
from analyzer import generate_report

load_dotenv()

app = Flask(__name__)

TWILIO_ACCOUNT_SID = os.environ.get("TWILIO_ACCOUNT_SID")
TWILIO_AUTH_TOKEN = os.environ.get("TWILIO_AUTH_TOKEN")
TWILIO_WHATSAPP_FROM = os.environ.get("TWILIO_WHATSAPP_FROM")  # e.g. "whatsapp:+14155238886"

twilio_client = Client(TWILIO_ACCOUNT_SID, TWILIO_AUTH_TOKEN) if TWILIO_ACCOUNT_SID else None


def send_whatsapp_message(to_number: str, body: str):
    """Send a WhatsApp message via Twilio's REST API (used for the async final reply)."""
    if not twilio_client:
        print("[WARN] Twilio client not configured, cannot send message. Body was:\n", body)
        return
    # WhatsApp messages have a length limit; split into chunks of ~1500 chars if needed.
    max_len = 1500
    chunks = [body[i:i + max_len] for i in range(0, len(body), max_len)] or [body]
    for chunk in chunks:
        twilio_client.messages.create(
            from_=TWILIO_WHATSAPP_FROM,
            to=to_number,
            body=chunk,
        )


def extract_ticker(raw_text: str) -> str:
    """Clean up user input into a bare ticker symbol, e.g. 'aapl' / '$AAPL' / 'AAPL' -> 'AAPL'."""
    ticker = raw_text.strip().upper().lstrip("$")
    return ticker


def process_request(user_message: str, from_number: str):
    """Runs the full pipeline in a background thread and sends the result back."""
    ticker = extract_ticker(user_message)

    if not ticker or not ticker.replace(".", "").isalpha() or len(ticker) > 6:
        send_whatsapp_message(
            from_number,
            f"\"{user_message}\" không giống mã cổ phiếu hợp lệ. "
            "Gửi mã ticker thôi nhé, ví dụ: AAPL, NVDA, MSFT."
        )
        return

    try:
        try:
            data = get_dataroma_data(ticker)
        except DataromaError as e:
            send_whatsapp_message(
                from_number,
                f"Không lấy được dữ liệu cho mã {ticker} từ Dataroma:\n{e}\n\n"
                "Có thể mã này không được superinvestor nào nắm giữ, hoặc bạn gõ sai mã."
            )
            return

        report = generate_report(data)
        send_whatsapp_message(from_number, report)

    except Exception as e:
        traceback.print_exc()
        try:
            send_whatsapp_message(
                from_number,
                f"Xin lỗi, đã có lỗi xảy ra khi xử lý yêu cầu: {e}"
            )
        except Exception:
            traceback.print_exc()


@app.route("/whatsapp", methods=["POST"])
def whatsapp_webhook():
    incoming_msg = request.form.get("Body", "").strip()
    from_number = request.form.get("From", "")  # format: "whatsapp:+84..."

    resp = MessagingResponse()

    if not incoming_msg:
        resp.message("Hãy gửi mã cổ phiếu bạn muốn phân tích (vd: AAPL, NVDA, TSLA).")
        return str(resp)

    # Immediate acknowledgement (fast, so Twilio/WhatsApp doesn't time out)
    resp.message(f"🔎 Đang phân tích mã \"{incoming_msg.upper()}\" trên Dataroma, chờ mình chút nhé...")

    # Do the slow work (network calls + LLM) in the background, reply async
    thread = threading.Thread(target=process_request, args=(incoming_msg, from_number))
    thread.start()

    return str(resp)


@app.route("/", methods=["GET"])
def health_check():
    return "WhatsApp Dataroma Agent is running."


if __name__ == "__main__":
    port = int(os.environ.get("PORT", 5000))
    app.run(host="0.0.0.0", port=port, debug=True)

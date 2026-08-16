"""
Thin client for the Zalo Official Account (OA) API.

Handles:
  - Sending text messages to a user (POST /v3.0/oa/message/cs)
  - Verifying inbound webhook signatures (X-ZEvent-Signature)
  - Refreshing the OA access token

Zalo access tokens expire after ~1 hour. The refresh token is valid for
~3 months but ROTATES on every refresh call - the old one stops working
the moment a new one is issued. To survive app restarts we persist the
current {access_token, refresh_token, expires_at} to a local JSON file
(.zalo_tokens.json, gitignored) instead of just holding them in memory,
seeded from ZALO_OA_ACCESS_TOKEN / ZALO_OA_REFRESH_TOKEN in .env on first
run.

One-time setup (done by a human via the Zalo for Developers dashboard):
  1. Create/verify a Zalo Official Account at https://oa.zalo.me
  2. Register an app at https://developers.zalo.me and link it to the OA
  3. Get an initial access_token + refresh_token via the OAuth
     authorization-code flow (see README) and put them in .env
  4. Point the OA's webhook URL at <your-server>/zalo
"""

import hashlib
import json
import os
import time
from pathlib import Path

import requests

ZALO_APP_ID = os.environ.get("ZALO_APP_ID")
ZALO_APP_SECRET = os.environ.get("ZALO_APP_SECRET")

SEND_MESSAGE_URL = "https://openapi.zalo.me/v3.0/oa/message/cs"
REFRESH_TOKEN_URL = "https://oauth.zaloapp.com/v4/oa/access_token"

TOKEN_STORE_PATH = Path(__file__).parent / ".zalo_tokens.json"


class ZaloError(Exception):
    pass


def _load_tokens() -> dict:
    if TOKEN_STORE_PATH.exists():
        return json.loads(TOKEN_STORE_PATH.read_text(encoding="utf-8"))
    return {
        "access_token": os.environ.get("ZALO_OA_ACCESS_TOKEN"),
        "refresh_token": os.environ.get("ZALO_OA_REFRESH_TOKEN"),
        # Unknown expiry for a manually-obtained token (e.g. via API
        # Explorer, which gives no refresh token) - trust it until a send
        # actually fails, rather than force a refresh we may not be able
        # to do yet.
        "expires_at": None,
    }


def _save_tokens(tokens: dict):
    TOKEN_STORE_PATH.write_text(json.dumps(tokens), encoding="utf-8")


def _refresh_access_token() -> str:
    tokens = _load_tokens()

    if not (ZALO_APP_ID and ZALO_APP_SECRET and tokens.get("refresh_token")):
        raise ZaloError(
            "Missing ZALO_APP_ID / ZALO_APP_SECRET / ZALO_OA_REFRESH_TOKEN - "
            "cannot refresh the OA access token. See README for setup."
        )

    resp = requests.post(
        REFRESH_TOKEN_URL,
        headers={"secret_key": ZALO_APP_SECRET},
        data={
            "app_id": ZALO_APP_ID,
            "refresh_token": tokens["refresh_token"],
            "grant_type": "refresh_token",
        },
        timeout=15,
    )
    payload = resp.json()
    if "access_token" not in payload:
        raise ZaloError(f"Failed to refresh Zalo OA access token: {payload}")

    new_tokens = {
        "access_token": payload["access_token"],
        # Zalo issues a new refresh token on every refresh; the old one is
        # invalidated immediately, so we must persist this one or the next
        # restart will be unable to refresh at all.
        "refresh_token": payload.get("refresh_token", tokens["refresh_token"]),
        "expires_at": time.time() + int(payload.get("expires_in", 3600)) - 60,
    }
    _save_tokens(new_tokens)
    return new_tokens["access_token"]


def _get_access_token() -> str:
    tokens = _load_tokens()
    expires_at = tokens.get("expires_at")
    if not tokens.get("access_token"):
        return _refresh_access_token()
    if expires_at is not None and time.time() >= expires_at:
        return _refresh_access_token()
    return tokens["access_token"]


def send_text_message(user_id: str, text: str):
    """Send a text message to a Zalo user via the OA 'customer service' API.

    Only works within the messaging window opened by the user's last
    interaction - Zalo restricts free-form OA messages outside that window,
    similar to WhatsApp's 24h session rule (see README for details)."""
    max_len = 2000
    chunks = [text[i:i + max_len] for i in range(0, len(text), max_len)] or [text]
    for chunk in chunks:
        resp = requests.post(
            SEND_MESSAGE_URL,
            headers={
                "Content-Type": "application/json",
                "access_token": _get_access_token(),
            },
            json={"recipient": {"user_id": user_id}, "message": {"text": chunk}},
            timeout=15,
        )
        payload = resp.json()
        if payload.get("error", 0) != 0:
            raise ZaloError(f"Zalo send message failed: {payload}")


def verify_webhook_signature(raw_body: bytes, timestamp: str, signature_header: str) -> bool:
    """Verify the X-ZEvent-Signature header Zalo sends with each webhook call.
    Formula: mac = sha256(app_id + raw_body + timestamp + app_secret)."""
    if not signature_header or not signature_header.startswith("mac="):
        return False
    if not (ZALO_APP_ID and ZALO_APP_SECRET):
        return False
    expected = hashlib.sha256(
        (ZALO_APP_ID + raw_body.decode("utf-8") + timestamp + ZALO_APP_SECRET).encode("utf-8")
    ).hexdigest()
    return signature_header[len("mac="):] == expected

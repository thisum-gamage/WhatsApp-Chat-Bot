import requests
import hmac
import hashlib
import logging

from app.config import META_APP_SECRET, WHATSAPP_TOKEN, PHONE_NUMBER_ID

logger = logging.getLogger(__name__)


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    if not META_APP_SECRET or not signature_header:
        return False
    if not signature_header.startswith("sha256="):
        return False

    expected_signature = (
        "sha256="
        + hmac.new(
            META_APP_SECRET.encode("utf-8"),
            raw_body,
            hashlib.sha256,
        ).hexdigest()
    )

    return hmac.compare_digest(expected_signature, signature_header)


def send_whatsapp_message(to_number: str, message_text: str):

    url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": message_text},
    }

    response = requests.post(url, headers=headers, json=payload, timeout=10)
    logger.info("Reply Status: %s | %s", response.status_code, response.text)


def send_whatsapp_custom_buttons(
    to: str, body_text: str, buttons: list[tuple[str, str]]
) -> None:
    """
    buttons: list of (button_id, button_title) tuples (max 3 buttons, title max 20 chars)
    """
    url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body_text},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": btn_id, "title": btn_title}}
                    for btn_id, btn_title in buttons
                ]
            },
        },
    }
    response = requests.post(url, headers=headers, json=payload, timeout=10)
    logger.info("Custom Button Status: %s | %s", response.status_code, response.text)


def send_whatsapp_list(
    to: str,
    body_text: str,
    button_text: str,
    section_title: str,
    rows: list[tuple[str, str]],
) -> None:
    """
    rows: list of (row_id, row_title) tuples (max 10 rows, title max 24 chars)
    """
    url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"
    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }
    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "list",
            "body": {"text": body_text},
            "action": {
                "button": button_text[:20],
                "sections": [
                    {
                        "title": section_title[:24],
                        "rows": [
                            {"id": row_id, "title": row_title[:24]}
                            for row_id, row_title in rows[:10]
                        ],
                    }
                ],
            },
        },
    }
    response = requests.post(url, headers=headers, json=payload, timeout=10)
    logger.info("List Status: %s | %s", response.status_code, response.text)

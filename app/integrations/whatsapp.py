import hashlib
import hmac
import logging
import requests

from app.config import META_APP_SECRET, PHONE_NUMBER_ID, WHATSAPP_TOKEN

logger = logging.getLogger(__name__)

WHATSAPP_API_URL = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"


def verify_meta_signature(raw_body: bytes, signature_header: str | None) -> bool:
    """Verify the X-Hub-Signature-256 header from Meta webhooks."""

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


def _send_payload(payload: dict, label: str = "Message") -> None:
    """Send a JSON payload to the WhatsApp Cloud API."""

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    try:
        response = requests.post(
            WHATSAPP_API_URL, headers=headers, json=payload, timeout=10
        )

        if response.ok:
            logger.info(
                "%s Status: %s | %s", label, response.status_code, response.text
            )

        else:
            logger.error(
                "%s Failed: %s | %s", label, response.status_code, response.text
            )

    except requests.RequestException:
        logger.exception("%s Request Error", label)


def send_whatsapp_message(to_number: str, message_text: str) -> None:
    """Send a plain text WhatsApp message."""

    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "text",
        "text": {"body": message_text},
    }
    _send_payload(payload, label="Reply")


def send_whatsapp_custom_buttons(
    to: str, body_text: str, buttons: list[tuple[str, str]]
) -> None:
    """Send interactive reply buttons (max 3 buttons, title max 20 chars)."""

    payload = {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {"text": body_text},
            "action": {
                "buttons": [
                    {"type": "reply", "reply": {"id": btn_id, "title": btn_title[:20]}}
                    for btn_id, btn_title in buttons[:3]
                ]
            },
        },
    }
    _send_payload(payload, label="Custom Button")


def send_whatsapp_list(
    to: str,
    body_text: str,
    button_text: str,
    section_title: str,
    rows: list[tuple[str, str]],
) -> None:
    """Send an interactive list menu (max 10 rows, title max 24 chars)."""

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
    _send_payload(payload, label="List")

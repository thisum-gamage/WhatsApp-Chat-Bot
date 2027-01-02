def build_text_payload(to: str, message_text: str) -> dict:
    """Build payload for a plain text WhatsApp message."""

    return {
        "messaging_product": "whatsapp",
        "to": to,
        "type": "text",
        "text": {"body": message_text},
    }


def build_buttons_payload(
    to: str, body_text: str, buttons: list[tuple[str, str]]
) -> dict:
    """Build payload for interactive reply buttons (max 3 buttons, title max 20 chars)."""

    return {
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


def build_list_payload(
    to: str,
    body_text: str,
    button_text: str,
    section_title: str,
    rows: list[tuple[str, str]],
) -> dict:
    """Build payload for an interactive list menu (max 10 rows, title max 24 chars)."""

    return {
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

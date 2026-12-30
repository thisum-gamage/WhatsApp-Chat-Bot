import json
import logging
import time
from collections import defaultdict
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse

from app.config import (
    VERIFY_TOKEN,
    ADMIN_WHATSAPP_NUMBER,
    RATE_LIMIT_MAX_MESSAGES,
    RATE_LIMIT_WINDOW_SECONDS,
    PHONE_NUMBER_ID,
)
from app.database import (
    init_db,
    save_booking,
    save_trip_booking,
    save_driver_registration,
    clear_history,
)
from app.whatsapp import (
    verify_meta_signature,
    send_whatsapp_message,
    send_whatsapp_buttons,
    send_whatsapp_custom_buttons,
)
from app.ai_service import get_ai_reply

app = FastAPI()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
user_request_times = defaultdict(list)
user_states = {}

FORMS_PATH = Path(__file__).parent / "forms.json"
with open(FORMS_PATH, "r", encoding="utf-8") as f:
    FORMS = json.load(f)


def is_rate_limited(sender: str) -> bool:
    now = time.time()

    recent = [
        t for t in user_request_times[sender] if now - t < RATE_LIMIT_WINDOW_SECONDS
    ]
    user_request_times[sender] = recent

    if len(recent) >= RATE_LIMIT_MAX_MESSAGES:
        return True

    user_request_times[sender].append(now)
    return False


def send_form_step(sender: str, flow: str, step_idx: int) -> None:
    """Sends a text prompt or button prompt with a progress bar."""
    form = FORMS[flow]
    steps = form["steps"]
    step = steps[step_idx]
    total = len(steps)
    filled = step_idx + 1
    bar = "▰" * filled + "▱" * (total - filled)

    body = (
        f"*{form['title']}*\n"
        f"{bar} Step {filled} of {total}\n\n"
        f"{step['prompt']}\n\n"
        "_(Type *cancel* anytime to stop)_"
    )

    if step["type"] == "buttons":
        buttons = [(f"form_opt:{opt}", opt) for opt in step["options"]]
        send_whatsapp_custom_buttons(sender, body, buttons)
    else:
        send_whatsapp_message(sender, body)


def send_confirmation_card(sender: str, flow: str, data: dict) -> None:
    """Builds and sends a summary card with Confirm / Cancel buttons."""
    form = FORMS[flow]
    lines = [f"📋 *Please confirm your details ({form['title']}):*\n"]
    for step in form["steps"]:
        val = data.get(step["field"], "-")
        lines.append(f"• *{step['label']}:* {val}")

    send_whatsapp_custom_buttons(
        sender,
        "\n".join(lines),
        [("btn_confirm_form", "✅ Confirm"), ("btn_cancel_form", "❌ Cancel")],
    )


def advance_form(sender: str, value: str) -> None:
    """Saves the current answer and moves to the next step or confirmation."""
    state = user_states.get(sender)
    if not state:
        return

    flow = state["flow"]
    steps = FORMS[flow]["steps"]
    step_idx = state["step"]
    field_name = steps[step_idx]["field"]

    state["data"][field_name] = value.strip()
    next_step = step_idx + 1

    if next_step < len(steps):
        state["step"] = next_step
        send_form_step(sender, flow, next_step)
    else:
        state["status"] = "confirming"
        send_confirmation_card(sender, flow, state["data"])


def start_form(sender: str, flow: str) -> None:
    user_states[sender] = {
        "flow": flow,
        "step": 0,
        "data": {},
        "status": "filling",
    }
    send_form_step(sender, flow, 0)


init_db()


@app.get("/health")
async def health_check():
    return {"status": "ok"}


@app.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return PlainTextResponse(content=challenge, status_code=200)
    else:
        return PlainTextResponse(content="Verification failed", status_code=403)


@app.post("/webhook")
async def receive_webhook(request: Request):
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not verify_meta_signature(raw_body, signature):
        logger.warning("Invalid webhook signature detected!")
        raise HTTPException(status_code=403, detail="Invalid signature")

    data = await request.json()

    try:
        value = data["entry"][0]["changes"][0]["value"]
        incoming_phone_id = value.get("metadata", {}).get("phone_number_id")

        if incoming_phone_id and incoming_phone_id != PHONE_NUMBER_ID:
            logger.info(
                "Ignoring webhook from non-production phone ID: %s", incoming_phone_id
            )
            return {"status": "ignored"}

        message = value["messages"][0]
        sender = message["from"]
        msg_type = message["type"]

        if is_rate_limited(sender):
            logger.warning("Rate limit exceeded for sender: %s", sender)
            return {"status": "rate_limited"}

        if msg_type == "text":
            text = message["text"]["body"]
            logger.info("Incoming text | Sender: %s", sender)

            cmd = text.strip().lower()

            if cmd in ["hi", "hello", "hey", "menu", "start"]:
                user_states.pop(sender, None)
                send_whatsapp_buttons(sender)

            elif cmd == "cancel":
                user_states.pop(sender, None)
                send_whatsapp_message(
                    sender, "Cancelled! Type *menu* anytime to start again. 😊"
                )

            elif cmd in ["reset", "clear"]:
                user_states.pop(sender, None)
                clear_history(sender)
                send_whatsapp_message(
                    sender, "Chat memory cleared! How can I help you? 😊"
                )

            elif sender in user_states:
                state = user_states[sender]
                if state.get("status") == "confirming":
                    send_whatsapp_custom_buttons(
                        sender,
                        "Please tap *Confirm* or *Cancel* below to finish. 😊",
                        [
                            ("btn_confirm_form", "✅ Confirm"),
                            ("btn_cancel_form", "❌ Cancel"),
                        ],
                    )
                else:
                    current_step = FORMS[state["flow"]]["steps"][state["step"]]
                    if current_step["type"] == "buttons":
                        buttons = [
                            (f"form_opt:{opt}", opt) for opt in current_step["options"]
                        ]
                        send_whatsapp_custom_buttons(
                            sender, "Please tap one of the buttons below. 😊", buttons
                        )
                    else:
                        advance_form(sender, text)

            else:
                ai_reply = get_ai_reply(sender, text)
                send_whatsapp_message(sender, ai_reply)

        elif msg_type == "interactive":
            button_id = message["interactive"]["button_reply"]["id"]
            logger.info("Button clicked | Sender: %s | ID: %s", sender, button_id)

            if button_id == "btn_book":
                send_whatsapp_custom_buttons(
                    sender,
                    "What would you like to book? 😊",
                    [
                        ("btn_book_school", "🏫 School Transport"),
                        ("btn_book_trip", "🗺️ Trip / Hire"),
                    ],
                )

            elif button_id == "btn_book_school":
                start_form(sender, "booking")

            elif button_id == "btn_book_trip":
                start_form(sender, "trip")

            elif button_id == "btn_driver":
                start_form(sender, "driver")

            elif button_id.startswith("form_opt:"):
                selected = button_id.split("form_opt:", 1)[1]
                advance_form(sender, selected)

            elif button_id == "btn_confirm_form":
                state = user_states.pop(sender, None)
                if not state or state.get("status") != "confirming":
                    send_whatsapp_message(
                        sender, "No pending submission found. Type *menu* to start! 😊"
                    )
                else:
                    flow = state["flow"]
                    form_data = state["data"]

                    if flow == "booking":
                        save_booking(sender, form_data)
                        send_whatsapp_message(
                            sender,
                            "✅ *Booking request submitted!*\nOur team will review it and contact you soon. Thank you for choosing School Service Sri Lanka! 🚐",
                        )

                    elif flow == "trip":
                        save_trip_booking(sender, form_data)
                        send_whatsapp_message(
                            sender,
                            "✅ *Trip / Hire request submitted!*\nOur team will check availability and contact you soon. Thank you! 🗺️",
                        )

                    else:
                        save_driver_registration(sender, form_data)
                        send_whatsapp_message(
                            sender,
                            "✅ *Driver registration submitted!*\nOur team will review your application and contact you soon. Thank you! 👨‍✈️",
                        )

                    title = FORMS[flow]["title"]
                    admin_lines = [f"🆕 *{title}*"]
                    for step in FORMS[flow]["steps"]:
                        admin_lines.append(
                            f"{step['label']}: {form_data.get(step['field'], '-')}"
                        )
                    admin_lines.append(f"WhatsApp: +{sender}")
                    admin_msg = "\n".join(admin_lines)

                    if ADMIN_WHATSAPP_NUMBER:
                        try:
                            send_whatsapp_message(ADMIN_WHATSAPP_NUMBER, admin_msg)
                        except Exception as e:
                            logger.error("Failed to send admin notification: %s", e)

            elif button_id == "btn_cancel_form":
                user_states.pop(sender, None)
                send_whatsapp_message(
                    sender, "Cancelled! Type *menu* anytime to start again. 😊"
                )

            elif button_id == "btn_contact":
                send_whatsapp_message(
                    sender,
                    "📞 *Contact School Service Sri Lanka*\n\n"
                    "• Phone: +94 77 6143086\n"
                    "• WhatsApp: +94 77 5198182\n"
                    "• Email: sinethudantha527@gmail.com\n"
                    "• Area: Currently available only in Galle\n"
                    "• Live GPS Tracking: Coming Soon 📍",
                )

    except (KeyError, IndexError):
        pass

    return {"status": "ok"}

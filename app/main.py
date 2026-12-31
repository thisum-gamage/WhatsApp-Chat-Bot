import json
import logging
import time
import re
from collections import defaultdict, deque
from pathlib import Path
from fastapi import FastAPI, Request, HTTPException
from fastapi.responses import PlainTextResponse
from datetime import datetime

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
    send_whatsapp_list,
    send_whatsapp_custom_buttons,
)
from app.ai_service import get_ai_reply

from app.sheets import (
    append_booking_to_sheet,
    append_trip_to_sheet,
    append_driver_to_sheet,
)

app = FastAPI()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
user_request_times = defaultdict(list)
user_states = {}
processed_message_ids = deque(maxlen=500)

BASE_DIR = Path(__file__).parent
with open(BASE_DIR / "forms.json", "r", encoding="utf-8") as f:
    FORMS = json.load(f)

with open(BASE_DIR / "messages.json", "r", encoding="utf-8") as f:
    MESSAGES = json.load(f)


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


def validate_field(field: str, value: str) -> tuple[bool, str, str]:
    """Validates user input based on field name."""
    text = value.strip()
    if not text:
        return False, text, "Please enter a value to continue. 😊"

    if field == "phone":
        digits = re.sub(r"[\s\-()]", "", text)
        if re.fullmatch(r"07\d{8}", digits):
            return True, f"+94{digits[1:]}", ""
        if re.fullmatch(r"\+947\d{8}", digits):
            return True, digits, ""
        if re.fullmatch(r"947\d{8}", digits):
            return True, f"+{digits}", ""
        return (
            False,
            text,
            "That doesn't look like a valid Sri Lankan mobile number. 😊\n\nPlease enter a 10-digit number (e.g. `0771234567`).",
        )

    if field == "email":
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
            return True, text.lower(), ""
        return (
            False,
            text,
            "That doesn't look like a valid email address. 😊\n\nExample: `name@example.com`",
        )

    if field == "trip_date":
        parsed = None
        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                parsed = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue
        if not parsed:
            return (
                False,
                text,
                "Please enter a valid date in `DD/MM/YYYY` format. 😊\n\nExample: `15/01/2027`",
            )
        if parsed < datetime.now().date():
            return (
                False,
                text,
                "That date is in the past! 😊\n\nPlease enter a future date (e.g. `15/01/2027`).",
            )
        return True, parsed.strftime("%d/%m/%Y"), ""

    if field == "vehicle_number":
        if len(text) < 4:
            return (
                False,
                text,
                "Please enter a valid vehicle registration number. 😊\n\nExample: `ABC-1234`",
            )
        return True, text.upper(), ""

    return True, text, ""


def send_menu(sender: str, menu_key: str) -> None:
    """Sends a menu (main_menu or book_menu) from app/messages.json."""
    menu = MESSAGES[menu_key]
    buttons = [(b["id"], b["title"]) for b in menu["buttons"]]
    send_whatsapp_custom_buttons(sender, menu["text"], buttons)


def send_form_step(
    sender: str, flow: str, step_idx: int, is_editing: bool = False
) -> None:
    """Sends a text prompt or button prompt with a progress bar."""
    form = FORMS[flow]
    steps = form["steps"]
    step = steps[step_idx]

    if is_editing:
        body = (
            f"✏️ *Edit {step['label']}*\n\n"
            f"{step['prompt']}\n\n"
            f"{MESSAGES['system']['cancel_hint']}"
        )
    else:
        total = len(steps)
        filled = step_idx + 1
        bar = "▰" * filled + "▱" * (total - filled)
        body = (
            f"*{form['title']}*\n"
            f"{bar} Step {filled} of {total}\n\n"
            f"{step['prompt']}\n\n"
            f"{MESSAGES['system']['cancel_hint']}"
        )

    if step["type"] == "buttons":
        buttons = [(f"form_opt:{opt}", opt) for opt in step["options"]]
        send_whatsapp_custom_buttons(sender, body, buttons)
    else:
        send_whatsapp_message(sender, body)


def send_confirmation_card(sender: str, flow: str, data: dict) -> None:
    """Builds and sends a summary card with Confirm / Edit / Cancel buttons."""
    form = FORMS[flow]
    lines = [
        "📋 *Review Your Request*",
        f"_{form['title']}_\n",
    ]
    for step in form["steps"]:
        val = data.get(step["field"], "-")
        lines.append(f"• *{step['label']}:* {val}")
    lines.append("\nIs everything correct?")

    send_whatsapp_custom_buttons(
        sender,
        "\n".join(lines),
        [
            ("btn_confirm_form", "✅ Confirm"),
            ("btn_edit_form", "✏️ Edit details"),
            ("btn_cancel_form", "❌ Cancel"),
        ],
    )


def send_edit_menu(sender: str, flow: str) -> None:
    """Shows a WhatsApp list menu of fields the user can edit."""
    steps = FORMS[flow]["steps"]
    rows = [(f"edit_step:{idx}", step["label"]) for idx, step in enumerate(steps)]
    send_whatsapp_list(
        sender,
        "✏️ Which detail would you like to change?",
        "Choose field",
        "Request Details",
        rows,
    )


def advance_form(sender: str, value: str) -> None:
    """Saves the current answer and moves to the next step or confirmation."""
    state = user_states.get(sender)
    if not state:
        return

    flow = state["flow"]
    steps = FORMS[flow]["steps"]
    step_idx = state["step"]
    step = steps[step_idx]
    field_name = step["field"]

    if step["type"] == "text":
        is_valid, cleaned_val, error_msg = validate_field(field_name, value)
        if not is_valid:
            send_whatsapp_message(sender, error_msg)
            return
        state["data"][field_name] = cleaned_val
    else:
        state["data"][field_name] = value.strip()

    if state.get("status") == "editing":
        state["status"] = "confirming"
        send_confirmation_card(sender, flow, state["data"])
        return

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
        if "messages" not in value:
            return {"status": "ignored_status"}
        incoming_phone_id = value.get("metadata", {}).get("phone_number_id")

        if incoming_phone_id and incoming_phone_id != PHONE_NUMBER_ID:
            logger.info(
                "Ignoring webhook from non-production phone ID: %s", incoming_phone_id
            )
            return {"status": "ignored"}

        message = value["messages"][0]
        msg_id = message.get("id")
        if msg_id in processed_message_ids:
            logger.info("Skipping duplicate webhook message ID: %s", msg_id)
            return {"status": "duplicate"}
        if msg_id:
            processed_message_ids.append(msg_id)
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
                send_menu(sender, "main_menu")

            elif cmd == "cancel":
                user_states.pop(sender, None)
                send_whatsapp_message(sender, MESSAGES["system"]["cancelled"])

            elif cmd in ["reset", "clear"]:
                user_states.pop(sender, None)
                clear_history(sender)
                send_whatsapp_message(sender, MESSAGES["system"]["memory_cleared"])

            elif sender in user_states:
                state = user_states[sender]
                if state.get("status") == "confirming":
                    send_confirmation_card(sender, state["flow"], state["data"])
                elif state.get("status") == "selecting_edit":
                    send_edit_menu(sender, state["flow"])
                else:
                    current_step = FORMS[state["flow"]]["steps"][state["step"]]
                    if current_step["type"] == "buttons":
                        buttons = [
                            (f"form_opt:{opt}", opt) for opt in current_step["options"]
                        ]
                        send_whatsapp_custom_buttons(
                            sender, MESSAGES["system"]["tap_option"], buttons
                        )
                    else:
                        advance_form(sender, text)

            else:
                ai_reply = get_ai_reply(sender, text)
                send_whatsapp_message(sender, ai_reply)

        elif msg_type == "interactive":
            interactive = message["interactive"]
            interactive_type = interactive.get("type")

            if interactive_type == "button_reply":
                button_id = interactive["button_reply"]["id"]
            elif interactive_type == "list_reply":
                button_id = interactive["list_reply"]["id"]
            else:
                return {"status": "ignored_interactive"}

            logger.info("Interactive reply | Sender: %s | ID: %s", sender, button_id)

            if button_id == "btn_book":
                send_menu(sender, "book_menu")

            elif button_id == "btn_book_school":
                start_form(sender, "booking")

            elif button_id == "btn_book_trip":
                start_form(sender, "trip")

            elif button_id == "btn_driver":
                start_form(sender, "driver")

            elif button_id.startswith("form_opt:"):
                selected = button_id.split("form_opt:", 1)[1]
                advance_form(sender, selected)

            elif button_id == "btn_edit_form":
                state = user_states.get(sender)
                if not state:
                    send_whatsapp_message(sender, MESSAGES["system"]["no_pending"])
                else:
                    state["status"] = "selecting_edit"
                    send_edit_menu(sender, state["flow"])

            elif button_id.startswith("edit_step:"):
                state = user_states.get(sender)
                if not state:
                    send_whatsapp_message(sender, MESSAGES["system"]["no_pending"])
                else:
                    idx = int(button_id.split("edit_step:", 1)[1])
                    state["step"] = idx
                    state["status"] = "editing"
                    send_form_step(sender, state["flow"], idx, is_editing=True)

            elif button_id == "btn_confirm_form":
                state = user_states.pop(sender, None)
                if not state or state.get("status") != "confirming":
                    send_whatsapp_message(sender, MESSAGES["system"]["no_pending"])
                else:
                    flow = state["flow"]
                    form_data = state["data"]

                    if flow == "booking":
                        save_booking(sender, form_data)
                        append_booking_to_sheet(sender, form_data)

                    elif flow == "trip":
                        save_trip_booking(sender, form_data)
                        append_trip_to_sheet(sender, form_data)

                    else:
                        save_driver_registration(sender, form_data)
                        append_driver_to_sheet(sender, form_data)

                    send_whatsapp_message(sender, MESSAGES["success"][flow])

                    title = FORMS[flow]["title"]
                    admin_lines = [f"🆕 *{title}*"]
                    for step in FORMS[flow]["steps"]:
                        admin_lines.append(
                            f"{step['label']}: {form_data.get(step['field'], '-')}"
                        )
                    admin_lines.append(f"WhatsApp: +{sender}")
                    admin_msg = "\n".join(admin_lines)

                    if ADMIN_WHATSAPP_NUMBER:
                        admin_numbers = [
                            num.strip()
                            for num in ADMIN_WHATSAPP_NUMBER.split(",")
                            if num.strip()
                        ]
                        for admin_num in admin_numbers:
                            try:
                                send_whatsapp_message(admin_num, admin_msg)
                            except Exception as e:
                                logger.error(
                                    "Failed to send admin notification to %s: %s",
                                    admin_num,
                                    e,
                                )

            elif button_id == "btn_cancel_form":
                user_states.pop(sender, None)
                send_whatsapp_message(sender, MESSAGES["system"]["cancelled"])

            elif button_id == "btn_contact":
                send_whatsapp_message(sender, MESSAGES["contact_info"])

    except (KeyError, IndexError):
        pass

    return {"status": "ok"}

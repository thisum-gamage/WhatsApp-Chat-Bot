import json
import logging
from pathlib import Path

from app.config import ADMIN_WHATSAPP_NUMBER
from app.integrations.google_sheets import (
    append_booking_to_sheet,
    append_driver_to_sheet,
    append_trip_to_sheet,
)
from app.integrations.supabase import (
    save_booking,
    save_driver_registration,
    save_trip_booking,
)
from app.integrations.whatsapp import (
    send_whatsapp_custom_buttons,
    send_whatsapp_list,
    send_whatsapp_message,
)
from app.services.state import user_states
from app.services.validators import validate_field

logger = logging.getLogger(__name__)

DATA_DIR = Path(__file__).resolve().parent.parent / "data"

with open(DATA_DIR / "forms.json", "r", encoding="utf-8") as f:
    FORMS = json.load(f)

with open(DATA_DIR / "messages.json", "r", encoding="utf-8") as f:
    MESSAGES = json.load(f)


def send_menu(sender: str, menu_key: str) -> None:
    """Send a menu (main_menu or book_menu) from data/messages.json."""
    menu = MESSAGES[menu_key]
    buttons = [(b["id"], b["title"]) for b in menu["buttons"]]
    send_whatsapp_custom_buttons(sender, menu["text"], buttons)


def send_form_step(
    sender: str, flow: str, step_idx: int, is_editing: bool = False
) -> None:
    """Send a text prompt or button prompt with a progress bar."""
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
    """Build and send a summary card with Confirm / Edit / Cancel buttons."""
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
    """Show a WhatsApp list menu of fields the user can edit."""
    steps = FORMS[flow]["steps"]
    rows = [(f"edit_step:{idx}", step["label"]) for idx, step in enumerate(steps)]
    send_whatsapp_list(
        sender,
        "✏️ Which detail would you like to change?",
        "Choose field",
        "Request Details",
        rows,
    )


def start_form(sender: str, flow: str) -> None:
    """Initialize a new form session for the user."""
    user_states[sender] = {
        "flow": flow,
        "step": 0,
        "data": {},
        "status": "filling",
    }
    send_form_step(sender, flow, 0)


def advance_form(sender: str, value: str) -> None:
    """Validate/save the current answer and advance to the next step or confirmation."""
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


def submit_form(sender: str, flow: str, form_data: dict) -> None:
    """Save the confirmed form to Supabase, sync to Google Sheets, and notify admins."""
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
        admin_lines.append(f"{step['label']}: {form_data.get(step['field'], '-')}")
    admin_lines.append(f"WhatsApp: +{sender}")
    admin_msg = "\n".join(admin_lines)

    if ADMIN_WHATSAPP_NUMBER:
        admin_numbers = [
            num.strip() for num in ADMIN_WHATSAPP_NUMBER.split(",") if num.strip()
        ]
        for admin_num in admin_numbers:
            try:
                send_whatsapp_message(admin_num, admin_msg)
            except Exception:
                logger.exception("Failed to send admin notification to %s", admin_num)

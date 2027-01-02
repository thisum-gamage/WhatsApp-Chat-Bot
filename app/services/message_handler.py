import logging

from app.integrations.supabase import clear_history
from app.integrations.whatsapp import (
    send_whatsapp_custom_buttons,
    send_whatsapp_message,
)
from app.services.ai_service import get_ai_reply
from app.services.form_service import (
    FORMS,
    MESSAGES,
    advance_form,
    send_confirmation_card,
    send_edit_menu,
    send_form_step,
    send_menu,
    start_form,
    submit_form,
)
from app.services.state import user_states

logger = logging.getLogger(__name__)


def handle_text_message(sender: str, text: str) -> None:
    """Route incoming plain text messages."""
    logger.info("Incoming text | Sender: %s", sender)
    cmd = text.strip().lower()

    if cmd in ["hi", "hello", "hey", "menu", "start"]:
        user_states.pop(sender, None)
        send_menu(sender, "main_menu")
        return

    if cmd == "cancel":
        user_states.pop(sender, None)
        send_whatsapp_message(sender, MESSAGES["system"]["cancelled"])
        return

    if cmd in ["reset", "clear"]:
        user_states.pop(sender, None)
        clear_history(sender)
        send_whatsapp_message(sender, MESSAGES["system"]["memory_cleared"])
        return

    if sender in user_states:
        state = user_states[sender]
        if state.get("status") == "confirming":
            send_confirmation_card(sender, state["flow"], state["data"])
        elif state.get("status") == "selecting_edit":
            send_edit_menu(sender, state["flow"])
        else:
            current_step = FORMS[state["flow"]]["steps"][state["step"]]
            if current_step["type"] == "buttons":
                buttons = [(f"form_opt:{opt}", opt) for opt in current_step["options"]]
                send_whatsapp_custom_buttons(
                    sender, MESSAGES["system"]["tap_option"], buttons
                )
            else:
                advance_form(sender, text)
        return

    ai_reply = get_ai_reply(sender, text)
    send_whatsapp_message(sender, ai_reply)


def handle_interactive_message(sender: str, button_id: str) -> None:
    """Route incoming button and list reply interactions."""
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
            submit_form(sender, state["flow"], state["data"])
    elif button_id == "btn_cancel_form":
        user_states.pop(sender, None)
        send_whatsapp_message(sender, MESSAGES["system"]["cancelled"])
    elif button_id == "btn_contact":
        send_whatsapp_message(sender, MESSAGES["contact_info"])

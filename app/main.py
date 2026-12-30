import logging
import time
from collections import defaultdict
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
    save_driver_registration,
    clear_history,
)
from app.whatsapp import (
    verify_meta_signature,
    send_whatsapp_message,
    send_whatsapp_buttons,
)
from app.ai_service import get_ai_reply

app = FastAPI()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)
user_request_times = defaultdict(list)

user_states = {}

BOOKING_STEPS = [
    ("parent_name", "1/5 Please enter the *Parent Name*:"),
    ("phone", "2/5 Please enter your *Phone Number* (e.g., 07XXXXXXXX):"),
    ("school", "3/5 Please enter the *School Name*:"),
    ("location", "4/5 Please enter your *Pickup Location*:"),
    ("vehicle", "5/5 Please enter *Vehicle Type* (School Van / School Bus):"),
]

DRIVER_STEPS = [
    ("full_name", "1/7 Please enter your *Full Name*:"),
    ("email", "2/7 Please enter your *Email Address*:"),
    ("phone", "3/7 Please enter your *Phone Number*:"),
    ("vehicle_type", "4/7 Please enter *Vehicle Type* (School Van / Bus / Car):"),
    ("vehicle_number", "5/7 Please enter your *Vehicle Registration Number*:"),
    ("service_area", "6/7 Please enter your *Service Area*:"),
    ("experience", "7/7 Please enter your *Driving Experience* (e.g., 2-5 years):"),
]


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


def handle_form_step(sender: str, text: str) -> bool:
    """Returns True if the user is inside an active form flow."""
    state = user_states.get(sender)
    if not state:
        return False

    flow = state["flow"]
    steps = BOOKING_STEPS if flow == "booking" else DRIVER_STEPS
    step_idx = state["step"]
    field_name, _ = steps[step_idx]

    state["data"][field_name] = text.strip()
    next_step = step_idx + 1

    if next_step < len(steps):
        state["step"] = next_step
        _, next_prompt = steps[next_step]
        send_whatsapp_message(
            sender,
            f"{next_prompt}\n\n_(Type *cancel* anytime to stop)_",
        )
        return True

    data = state["data"]
    user_states.pop(sender, None)

    if flow == "booking":
        save_booking(sender, data)
        send_whatsapp_message(
            sender,
            "✅ *Booking request submitted!*\nOur team will review it and contact you soon. Thank you for choosing School Service Sri Lanka! 🚐",
        )
        admin_msg = (
            "🆕 *New School Transport Booking*\n"
            f"Parent: {data.get('parent_name')}\n"
            f"Phone: {data.get('phone')}\n"
            f"School: {data.get('school')}\n"
            f"Location: {data.get('location')}\n"
            f"Vehicle: {data.get('vehicle')}\n"
            f"WhatsApp: +{sender}"
        )
    else:
        save_driver_registration(sender, data)
        send_whatsapp_message(
            sender,
            "✅ *Driver registration submitted!*\nOur team will review your application and contact you soon. Thank you! 👨‍✈️",
        )
        admin_msg = (
            "🆕 *New Driver Registration*\n"
            f"Name: {data.get('full_name')}\n"
            f"Email: {data.get('email')}\n"
            f"Phone: {data.get('phone')}\n"
            f"Vehicle: {data.get('vehicle_type')} ({data.get('vehicle_number')})\n"
            f"Area: {data.get('service_area')}\n"
            f"Experience: {data.get('experience')}\n"
            f"WhatsApp: +{sender}"
        )

    if ADMIN_WHATSAPP_NUMBER:
        try:
            send_whatsapp_message(ADMIN_WHATSAPP_NUMBER, admin_msg)
        except Exception as e:
            logger.error("Failed to send admin notification: %s", e)
    return True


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

            elif handle_form_step(sender, text):
                pass

            else:
                ai_reply = get_ai_reply(sender, text)
                send_whatsapp_message(sender, ai_reply)

        elif msg_type == "interactive":
            button_id = message["interactive"]["button_reply"]["id"]
            logger.info("Button clicked | Sender: %s | ID: %s", sender, button_id)

            if button_id == "btn_book":
                user_states[sender] = {"flow": "booking", "step": 0, "data": {}}
                _, first_prompt = BOOKING_STEPS[0]
                send_whatsapp_message(
                    sender,
                    f"Let's book your school transport! 🚐\n\n{first_prompt}\n\n_(Type *cancel* anytime to stop)_",
                )

            elif button_id == "btn_driver":
                user_states[sender] = {"flow": "driver", "step": 0, "data": {}}
                _, first_prompt = DRIVER_STEPS[0]
                send_whatsapp_message(
                    sender,
                    f"Join School Service Sri Lanka! 👨‍✈️\n\n{first_prompt}\n\n_(Type *cancel* anytime to stop)_",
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

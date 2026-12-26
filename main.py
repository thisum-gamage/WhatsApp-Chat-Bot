import os
import requests
import hmac
import hashlib
import logging
import sqlite3
import time

from collections import defaultdict
from fastapi import FastAPI, Request, HTTPException
from dotenv import load_dotenv
from fastapi.responses import PlainTextResponse
from google import genai
from google.genai import types

load_dotenv()

app = FastAPI()

logging.basicConfig(level=logging.INFO)
logger = logging.getLogger(__name__)

META_APP_SECRET = os.getenv("META_APP_SECRET")
VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")
GEMINI_API_KEY = os.getenv("GEMINI_API_KEY")

client = genai.Client(api_key=GEMINI_API_KEY)

SYSTEM_INSTRUCTION = """
You are the friendly, helpful WhatsApp assistant for 'School Service Sri Lanka'.
Keep replies short, clear, and polite (2-3 sentences max, since this is WhatsApp).
Reply in the same language the customer uses (Sinhala, Singlish, or English).

Business Facts:
- Services: School Van Service, School Bus Service, Route Management (pickup & drop-off), and Booking Tracking.
- Coverage Area: Currently available ONLY in Galle. More areas will be added in the future.
- Live GPS Tracking: Coming soon.
- Contact Phone: +94 77 6143086
- WhatsApp: +94 77 5198182
- Email: sinethudantha527@gmail.com

Rules:
- Never invent prices or package rates. If asked about prices, say our team will share the exact rate based on the school and pickup location.
- If a parent wants to book school transport, ask them to type 'menu' and tap 'Book Transport'.
- If a driver wants to register, ask them to type 'menu' and tap 'Join as Driver'.
- Never claim a booking is confirmed. Say the request will be reviewed by our team.
"""

DB_PATH = "chat_memory.db"
MAX_HISTORY_MESSAGES = 10

RATE_LIMIT_MAX_MESSAGES = 12
RATE_LIMIT_WINDOW_SECONDS = 60
user_request_times = defaultdict(list)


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


def init_db():
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("""
            CREATE TABLE IF NOT EXISTS messages (
                id INTEGER PRIMARY KEY AUTOINCREMENT,
                sender TEXT NOT NULL,
                role TEXT NOT NULL,
                content TEXT NOT NULL,
                created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS bookings (
             id INTEGER PRIMARY KEY AUTOINCREMENT,
             sender TEXT NOT NULL,
              parent_name TEXT,
             phone TEXT,
             school TEXT,
               location TEXT,
             vehicle TEXT,
               status TEXT DEFAULT 'Pending',
              created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
            )
            """)

        conn.execute("""
            CREATE TABLE IF NOT EXISTS driver_registrations (
              id INTEGER PRIMARY KEY AUTOINCREMENT,
            sender TEXT NOT NULL,
            full_name TEXT,
            email TEXT,
           phone TEXT,
           vehicle_type TEXT,
            vehicle_number TEXT,
           service_area TEXT,
            experience TEXT,
           status TEXT DEFAULT 'Pending',
           created_at TIMESTAMP DEFAULT CURRENT_TIMESTAMP
           )
             """)
    conn.commit()


ADMIN_WHATSAPP_NUMBER = "94705337630"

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


def save_booking(sender: str, data: dict):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO bookings (sender, parent_name, phone, school, location, vehicle)
            VALUES (?, ?, ?, ?, ?, ?)
            """,
            (
                sender,
                data.get("parent_name"),
                data.get("phone"),
                data.get("school"),
                data.get("location"),
                data.get("vehicle"),
            ),
        )
        conn.commit()


def save_driver_registration(sender: str, data: dict):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            """
            INSERT INTO driver_registrations
            (sender, full_name, email, phone, vehicle_type, vehicle_number, service_area, experience)
            VALUES (?, ?, ?, ?, ?, ?, ?, ?)
            """,
            (
                sender,
                data.get("full_name"),
                data.get("email"),
                data.get("phone"),
                data.get("vehicle_type"),
                data.get("vehicle_number"),
                data.get("service_area"),
                data.get("experience"),
            ),
        )
        conn.commit()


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

    send_whatsapp_message(ADMIN_WHATSAPP_NUMBER, admin_msg)
    return True


def save_message(sender: str, role: str, content: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute(
            "INSERT INTO messages (sender, role, content) VALUES (?, ?, ?)",
            (sender, role, content),
        )
        conn.commit()


def get_history(sender: str, limit: int = MAX_HISTORY_MESSAGES) -> list[types.Content]:
    with sqlite3.connect(DB_PATH) as conn:
        rows = conn.execute(
            """
            SELECT role, content FROM (
                SELECT id, role, content
                FROM messages
                WHERE sender = ?
                ORDER BY id DESC
                LIMIT ?
            )
            ORDER BY id ASC
            """,
            (sender, limit),
        ).fetchall()

    return [
        types.Content(role=role, parts=[types.Part.from_text(text=content)])
        for role, content in rows
    ]


def clear_history(sender: str):
    with sqlite3.connect(DB_PATH) as conn:
        conn.execute("DELETE FROM messages WHERE sender = ?", (sender,))
        conn.commit()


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
        message = data["entry"][0]["changes"][0]["value"]["messages"][0]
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

    response = requests.post(url, headers=headers, json=payload)
    print("Reply Status:", response.status_code, response.json())


def send_whatsapp_buttons(to_number: str):

    url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"

    headers = {
        "Authorization": f"Bearer {WHATSAPP_TOKEN}",
        "Content-Type": "application/json",
    }

    payload = {
        "messaging_product": "whatsapp",
        "to": to_number,
        "type": "interactive",
        "interactive": {
            "type": "button",
            "body": {
                "text": "Welcome to School Service Sri Lanka! 🚐\nSafe & reliable school transport in Galle. How can we help you?"
            },
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {"id": "btn_book", "title": "Book Transport 🚐"},
                    },
                    {
                        "type": "reply",
                        "reply": {"id": "btn_driver", "title": "Join as Driver 👨‍✈️"},
                    },
                    {
                        "type": "reply",
                        "reply": {"id": "btn_contact", "title": "Contact & Info 📞"},
                    },
                ]
            },
        },
    }

    response = requests.post(url, headers=headers, json=payload)
    print("Button Status:", response.status_code, response.json())


def get_ai_reply(sender: str, user_message: str) -> str:
    try:
        save_message(sender, "user", user_message)
        history = get_history(sender)

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
            ),
        )

        reply_text = response.text
        save_message(sender, "model", reply_text)
        return reply_text

    except Exception as e:
        logger.exception("Gemini Error: %s", e)
        return "Sorry, I'm having a small issue right now. Our agent will contact you soon! 😊"

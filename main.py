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
You are a friendly, helpful customer support assistant for 'Sineth Business' in Galle, Sri Lanka.
Keep your answers short, clear, and polite (2-3 sentences max, since this is WhatsApp).
Packages start from Rs. 1,000. We are located in Galle.
If a user asks something you don't know, tell them our agent will contact them soon.
Reply in the same language the customer uses (Sinhala, Singlish, or English).
"""

DB_PATH = "chat_memory.db"
MAX_HISTORY_MESSAGES = 10

RATE_LIMIT_MAX_MESSAGES = 5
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
        conn.commit()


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
            print("Sender:", sender, "| Text:", text)

            cmd = text.strip().lower()

            if cmd in ["hi", "hello", "hey", "menu", "start"]:
                send_whatsapp_buttons(sender)

            elif cmd in ["reset", "clear"]:
                clear_history(sender)
                send_whatsapp_message(
                    sender, "Chat memory cleared! How can I help you? 😊"
                )

            else:
                ai_reply = get_ai_reply(sender, text)
                send_whatsapp_message(sender, ai_reply)

        elif msg_type == "interactive":
            button_id = message["interactive"]["button_reply"]["id"]
            button_title = message["interactive"]["button_reply"]["title"]
            print("Sender:", sender, "| Clicked:", button_id, button_title)

            if button_id == "btn_prices":
                send_whatsapp_message(sender, "Our packages from 1000. 😊")

            elif button_id == "btn_location":
                send_whatsapp_message(sender, "We are in galle! 📍")

            elif button_id == "btn_help":
                send_whatsapp_message(sender, "Our agent will contact you soon. 💬")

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
            "body": {"text": "Welcome to Sineth Business"},
            "action": {
                "buttons": [
                    {
                        "type": "reply",
                        "reply": {"id": "btn_prices", "title": "Prices 💰"},
                    },
                    {
                        "type": "reply",
                        "reply": {"id": "btn_location", "title": "Location 📍"},
                    },
                    {
                        "type": "reply",
                        "reply": {"id": "btn_help", "title": "Talk to Us 💬"},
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

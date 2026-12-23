import os
import requests

from fastapi import FastAPI, Request
from dotenv import load_dotenv
from fastapi.responses import PlainTextResponse
from google import genai
from google.genai import types

load_dotenv()

app = FastAPI()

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

user_chats = {}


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
async def receive_message(request: Request):
    data = await request.json()

    try:
        message = data["entry"][0]["changes"][0]["value"]["messages"][0]
        sender = message["from"]
        msg_type = message["type"]

        if msg_type == "text":
            text = message["text"]["body"]
            print("Sender:", sender, "| Text:", text)

            cmd = text.strip().lower()

            if cmd in ["hi", "hello", "hey", "menu", "start"]:
                send_whatsapp_buttons(sender)

            elif cmd in ["reset", "clear"]:
                user_chats.pop(sender, None)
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
        if sender not in user_chats:
            user_chats[sender] = client.chats.create(
                model="gemini-3.5-flash-lite",
                config=types.GenerateContentConfig(
                    system_instruction=SYSTEM_INSTRUCTION,
                ),
            )

        response = user_chats[sender].send_message(user_message)
        return response.text

    except Exception as e:

        print("Gemini Error:", e)
        return "Sorry, I'm having a small issue right now. Our agent will contact you soon! 😊"

import os
import requests

from fastapi import FastAPI, Request
from dotenv import load_dotenv
from fastapi.responses import PlainTextResponse

load_dotenv()

app = FastAPI()

VERIFY_TOKEN = os.getenv("VERIFY_TOKEN")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")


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
            send_whatsapp_buttons(sender)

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


        print("Sender:", sender)
        print("Message:", text)

        reply = f"You sent: {text}"
        send_whatsapp_message(sender, reply)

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


def send_whatsapp_button(to_number: str):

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

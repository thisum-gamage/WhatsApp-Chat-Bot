import os
import requests
from dotenv import load_dotenv

load_dotenv()

TEST_PHONE_NUMBER = os.getenv("TEST_PHONE_NUMBER")
WHATSAPP_TOKEN = os.getenv("WHATSAPP_TOKEN")
PHONE_NUMBER_ID = os.getenv("PHONE_NUMBER_ID")

url = f"https://graph.facebook.com/v25.0/{PHONE_NUMBER_ID}/messages"

headers = {
    "Authorization": f"Bearer {WHATSAPP_TOKEN}",
    "Content-Type": "application/json",
}

payload = {
    "messaging_product": "whatsapp",
    "to": TEST_PHONE_NUMBER,
    "type": "text",
    "text": {"body": "Hello Thisum"},
}

response = requests.post(url, headers=headers, json=payload)

print("Status Code:", response.status_code)
print("Response:", response.json())

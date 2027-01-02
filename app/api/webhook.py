import logging

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import PlainTextResponse

from app.config import PHONE_NUMBER_ID, VERIFY_TOKEN
from app.integrations.whatsapp import verify_meta_signature
from app.services.message_handler import (
    handle_interactive_message,
    handle_text_message,
)
from app.services.state import is_duplicate_message, is_rate_limited

logger = logging.getLogger(__name__)
router = APIRouter()


@router.get("/health")
async def health_check():
    return {"status": "ok"}


@router.get("/webhook")
async def verify_webhook(request: Request):
    mode = request.query_params.get("hub.mode")
    token = request.query_params.get("hub.verify_token")
    challenge = request.query_params.get("hub.challenge")

    if mode == "subscribe" and token == VERIFY_TOKEN:
        return PlainTextResponse(content=challenge, status_code=200)
    return PlainTextResponse(content="Verification failed", status_code=403)


@router.post("/webhook")
async def receive_webhook(request: Request):
    raw_body = await request.body()
    signature = request.headers.get("X-Hub-Signature-256")

    if not verify_meta_signature(raw_body, signature):
        logger.warning("Invalid webhook signature detected!")
        raise HTTPException(status_code=403, detail="Invalid signature")

    data = await request.json()

    try:
        value = data["entry"][0]["changes"][0]["value"]
    except (KeyError, IndexError, TypeError):
        logger.warning("Malformed webhook payload received")
        return {"status": "ignored_malformed"}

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
    if is_duplicate_message(msg_id):
        logger.info("Skipping duplicate webhook message ID: %s", msg_id)
        return {"status": "duplicate"}

    sender = message["from"]
    msg_type = message["type"]

    if is_rate_limited(sender):
        logger.warning("Rate limit exceeded for sender: %s", sender)
        return {"status": "rate_limited"}

    if msg_type == "text":
        handle_text_message(sender, message["text"]["body"])
    elif msg_type == "interactive":
        interactive = message["interactive"]
        interactive_type = interactive.get("type")
        if interactive_type == "button_reply":
            button_id = interactive["button_reply"]["id"]
        elif interactive_type == "list_reply":
            button_id = interactive["list_reply"]["id"]
        else:
            return {"status": "ignored_interactive"}
        handle_interactive_message(sender, button_id)

    return {"status": "ok"}

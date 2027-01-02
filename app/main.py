import logging

from fastapi import FastAPI

from app.api.webhook import router as webhook_router

logging.basicConfig(level=logging.INFO)

app = FastAPI(title="School Service Sri Lanka WhatsApp Bot")
app.include_router(webhook_router)

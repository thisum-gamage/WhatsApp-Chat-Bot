import logging
from google import genai
from google.genai import types

from app.integrations.supabase import save_message, get_history
from app.config import GEMINI_API_KEY, SYSTEM_INSTRUCTION

logger = logging.getLogger(__name__)

client = genai.Client(api_key=GEMINI_API_KEY)


def get_ai_reply(sender: str, user_message: str) -> str:
    """Save the user message, call Gemini with chat history, and save the reply."""

    try:
        save_message(sender, "user", user_message)
        rows = get_history(sender)

        history = [
            types.Content(
                role=row["role"],
                parts=[types.Part.from_text(text=row["content"])],
            )
            for row in rows
        ]

        response = client.models.generate_content(
            model="gemini-3.5-flash-lite",
            contents=history,
            config=types.GenerateContentConfig(
                system_instruction=SYSTEM_INSTRUCTION,
            ),
        )

        reply_text = response.text

        if not reply_text:
            logger.warning("Gemini returned an empty response")
            
            return "Sorry, I couldn't generate a response. Please try again. 😊"

        save_message(sender, "model", reply_text)
        return reply_text

    except Exception:
        logger.exception("Gemini API error")
        return "Sorry, I'm having a small issue right now. Our agent will contact you soon! 😊"

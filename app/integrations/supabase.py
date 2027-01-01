import logging
from google.genai import types
from supabase import create_client, Client

from app.config import SUPABASE_URL, SUPABASE_SECRET_KEY, MAX_HISTORY_MESSAGES

logger = logging.getLogger(__name__)

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)


def save_booking(sender: str, data: dict) -> None:
    """Save a school transport booking to Supabase."""

    supabase.table("bookings").insert(
        {
            "sender": sender,
            "parent_name": data.get("parent_name"),
            "phone": data.get("phone"),
            "school": data.get("school"),
            "location": data.get("location"),
            "vehicle": data.get("vehicle"),
        }
    ).execute()


def save_trip_booking(whatsapp_number: str, data: dict) -> None:
    """Save a trip/hire booking to Supabase."""

    supabase.table("trip_bookings").insert(
        {
            "whatsapp_number": whatsapp_number,
            "customer_name": data.get("customer_name"),
            "phone": data.get("phone"),
            "pickup_location": data.get("pickup_location"),
            "destination": data.get("destination"),
            "trip_date": data.get("trip_date"),
            "vehicle": data.get("vehicle"),
        }
    ).execute()


def save_driver_registration(sender: str, data: dict) -> None:
    """Save a driver registration record to Supabase."""

    supabase.table("driver_registrations").insert(
        {
            "sender": sender,
            "full_name": data.get("full_name"),
            "email": data.get("email"),
            "phone": data.get("phone"),
            "vehicle_type": data.get("vehicle_type"),
            "vehicle_number": data.get("vehicle_number"),
            "service_area": data.get("service_area"),
            "experience": data.get("experience"),
        }
    ).execute()


def save_message(sender: str, role: str, content: str) -> None:
    """Store a single chat message in conversation history."""

    supabase.table("messages").insert(
        {
            "sender": sender,
            "role": role,
            "content": content,
        }
    ).execute()


def get_history(sender: str, limit: int = MAX_HISTORY_MESSAGES) -> list[types.Content]:

    res = (
        supabase.table("messages")
        .select("role, content")
        .eq("sender", sender)
        .order("id", desc=True)
        .limit(limit)
        .execute()
    )
    rows = list(reversed(res.data))

    return [
        types.Content(
            role=row["role"], parts=[types.Part.from_text(text=row["content"])]
        )
        for row in rows
    ]


def clear_history(sender: str) -> None:
    """Delete all stored chat history for a user."""

    supabase.table("messages").delete().eq("sender", sender).execute()

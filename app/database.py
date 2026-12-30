from google.genai import types
from supabase import create_client, Client
from app.config import SUPABASE_URL, SUPABASE_SECRET_KEY, MAX_HISTORY_MESSAGES

supabase: Client = create_client(SUPABASE_URL, SUPABASE_SECRET_KEY)


def init_db():
    pass


def save_booking(sender: str, data: dict):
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


def save_driver_registration(sender: str, data: dict):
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


def save_message(sender: str, role: str, content: str):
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


def clear_history(sender: str):
    supabase.table("messages").delete().eq("sender", sender).execute()

import sqlite3
from google.genai import types
from config import DB_PATH, MAX_HISTORY_MESSAGES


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

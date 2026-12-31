import logging
import requests
from datetime import datetime, timezone, timedelta
from app.config import GOOGLE_SHEET_WEBHOOK_URL

logger = logging.getLogger(__name__)


def _append_row(tab_name: str, row: list) -> None:
    if not GOOGLE_SHEET_WEBHOOK_URL:
        return
    try:
        requests.post(
            GOOGLE_SHEET_WEBHOOK_URL,
            json={"tab": tab_name, "row": row},
            timeout=10,
        )
    except Exception as e:
        logger.error("Google Sheets sync failed (%s): %s", tab_name, e)


SL_TZ = timezone(timedelta(hours=5, minutes=30))


def _now() -> str:
    return datetime.now(SL_TZ).strftime("%Y-%m-%d %H:%M:%S")


def append_booking_to_sheet(sender: str, data: dict) -> None:
    _append_row(
        "Bookings",
        [
            _now(),
            f"+{sender}",
            data.get("parent_name", ""),
            data.get("phone", ""),
            data.get("school", ""),
            data.get("location", ""),
            data.get("vehicle", ""),
            "Pending",
        ],
    )


def append_trip_to_sheet(sender: str, data: dict) -> None:
    _append_row(
        "Trips",
        [
            _now(),
            f"+{sender}",
            data.get("customer_name", ""),
            data.get("phone", ""),
            data.get("pickup_location", ""),
            data.get("destination", ""),
            data.get("trip_date", ""),
            data.get("vehicle", ""),
            "Pending",
        ],
    )


def append_driver_to_sheet(sender: str, data: dict) -> None:
    _append_row(
        "Drivers",
        [
            _now(),
            f"+{sender}",
            data.get("full_name", ""),
            data.get("email", ""),
            data.get("phone", ""),
            data.get("vehicle_type", ""),
            data.get("vehicle_number", ""),
            data.get("service_area", ""),
            data.get("experience", ""),
            "Pending",
        ],
    )

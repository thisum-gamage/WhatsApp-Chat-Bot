import requests
import logging
from datetime import datetime, timedelta, timezone

from app.config import GOOGLE_SHEET_WEBHOOK_URL

logger = logging.getLogger(__name__)

SL_TZ = timezone(timedelta(hours=5, minutes=30))


def _now() -> str:
    """Return current Sri Lanka time as a formatted string."""

    return datetime.now(SL_TZ).strftime("%Y-%m-%d %H:%M:%S")


def _append_row(tab_name: str, row: list) -> None:
    """Send a row to the configured Google Sheets webhook."""

    if not GOOGLE_SHEET_WEBHOOK_URL:
        return

    try:
        response = requests.post(
            GOOGLE_SHEET_WEBHOOK_URL,
            json={"tab": tab_name, "row": row},
            timeout=10,
        )

        if not response.ok:
            logger.error(
                "Google Sheets sync failed (%s): %s | %s",
                tab_name,
                response.status_code,
                response.text,
            )

    except requests.RequestException:
        logger.exception("Google Sheets request error (%s)", tab_name)


def append_booking_to_sheet(sender: str, data: dict) -> None:
    """Append a school transport booking row to the Bookings tab."""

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
    """Append a trip/hire booking row to the Trips tab."""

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
    """Append a driver registration row to the Drivers tab."""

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

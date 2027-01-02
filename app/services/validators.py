import re
from datetime import datetime


def validate_field(field: str, value: str) -> tuple[bool, str, str]:
    """Validate user input based on field name. Returns (is_valid, cleaned_value, error_msg)."""

    text = value.strip()
    if not text:
        return False, text, "Please enter a value to continue. 😊"

    if field == "phone":
        digits = re.sub(r"[\s\-()]", "", text)

        if re.fullmatch(r"07\d{8}", digits):
            return True, f"+94{digits[1:]}", ""

        if re.fullmatch(r"\+947\d{8}", digits):
            return True, digits, ""

        if re.fullmatch(r"947\d{8}", digits):
            return True, f"+{digits}", ""

        return (
            False,
            text,
            "That doesn't look like a valid Sri Lankan mobile number. 😊\n\nPlease enter a 10-digit number (e.g. `0771234567`).",
        )

    if field == "email":
        if re.fullmatch(r"[^@\s]+@[^@\s]+\.[^@\s]+", text):
            return True, text.lower(), ""

        return (
            False,
            text,
            "That doesn't look like a valid email address. 😊\n\nExample: `name@example.com`",
        )

    if field == "trip_date":
        parsed = None

        for fmt in ("%d/%m/%Y", "%Y-%m-%d", "%d-%m-%Y"):
            try:
                parsed = datetime.strptime(text, fmt).date()
                break
            except ValueError:
                continue

        if not parsed:
            return (
                False,
                text,
                "Please enter a valid date in `DD/MM/YYYY` format. 😊\n\nExample: `15/01/2027`",
            )

        if parsed < datetime.now().date():
            return (
                False,
                text,
                "That date is in the past! 😊\n\nPlease enter a future date (e.g. `15/01/2027`).",
            )
        return True, parsed.strftime("%d/%m/%Y"), ""

    if field == "vehicle_number":

        if len(text) < 4:
            return (
                False,
                text,
                "Please enter a valid vehicle registration number. 😊\n\nExample: `ABC-1234`",
            )
        return True, text.upper(), ""

    return True, text, ""

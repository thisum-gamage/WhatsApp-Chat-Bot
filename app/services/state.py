import time
from collections import defaultdict, deque

from app.config import RATE_LIMIT_MAX_MESSAGES, RATE_LIMIT_WINDOW_SECONDS

user_request_times: dict[str, list[float]] = defaultdict(list)
user_states: dict[str, dict] = {}
processed_message_ids: deque[str] = deque(maxlen=500)


def is_rate_limited(sender: str) -> bool:
    """Return True if the sender exceeded the message rate limit."""

    now = time.time()
    recent = [
        t for t in user_request_times[sender] if now - t < RATE_LIMIT_WINDOW_SECONDS
    ]
    user_request_times[sender] = recent

    if len(recent) >= RATE_LIMIT_MAX_MESSAGES:
        return True

    user_request_times[sender].append(now)
    return False


def is_duplicate_message(msg_id: str | None) -> bool:
    """Return True if this WhatsApp message ID was already processed."""

    if not msg_id:
        return False
    if msg_id in processed_message_ids:
        return True

    processed_message_ids.append(msg_id)
    return False

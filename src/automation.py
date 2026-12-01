"""Conservative decision logic for reconnecting the selected VPN window."""
import math
import re
from status import State

RETRY_SECONDS = 5.0
HOLD_SECONDS = .25


def parse_interval(value):
    try:
        seconds = float(value)
    except (TypeError, ValueError):
        raise ValueError('فاصلهٔ اسکن باید عددی بین ۱ و ۳۶۰۰ ثانیه باشد.')
    if not math.isfinite(seconds) or not 1 <= seconds <= 3600:
        raise ValueError('فاصلهٔ اسکن باید عددی بین ۱ و ۳۶۰۰ ثانیه باشد.')
    return seconds


def connect_point(lines, width, height):
    """Find the power button above the *single* Connect label, or fail closed.

    Lines are (text, left, top, right, bottom) in full-frame pixel coordinates.
    Coordinates follow the layout visible in the provided Hotspot Shield image.
    """
    candidates = []
    for text, left, top, right, bottom in lines:
        if not re.fullmatch(r'\s*connect\s*', text, re.I):
            continue
        if not (0 <= left < right <= width and 0 <= top < bottom <= height):
            continue
        center_x = (left + right) / 2
        if not (.35 * width <= center_x <= .65 * width and .40 * height <= top <= .80 * height):
            continue
        y = top - .16 * height
        if .20 * height <= y <= .65 * height:
            candidates.append((round(center_x), round(y)))
    return candidates[0] if len(candidates) == 1 else None


def retry_due(state, point, now, last_attempt):
    return state == State.DISCONNECTED and point is not None and (last_attempt is None or now - last_attempt >= RETRY_SECONDS)


def next_delay(interval, state, point, now, last_attempt):
    if state == State.DISCONNECTED and point is not None and last_attempt is not None:
        remaining = RETRY_SECONDS - (now - last_attempt)
        if remaining > 0:
            return min(interval, remaining)
    return interval

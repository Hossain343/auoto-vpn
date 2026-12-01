"""Interpret only explicit Hotspot Shield UI markers, not general network state."""
import re
from enum import Enum


class State(Enum):
    CONNECTED = 'وصل'
    DISCONNECTED = 'قطع'
    CONNECTING = 'در حال اتصال'
    DISCONNECTING = 'در حال قطع شدن'
    UNKNOWN = 'نامشخص'


def classify(text):
    # Word boundaries prevent Connect from matching Connecting or Connection.
    text = text.casefold()
    # OCR can split transition words across spaces or hyphens. Only join
    # inside the transition word, never across lines or across unrelated words.
    for word in ('disconnecting', 'connecting'):
        spaced = r'[ \t.-]*'.join(map(re.escape, word))
        text = re.sub(r'(?<![a-z])' + spaced + r'(?![a-z])', word, text)
    def has(word):
        return re.search(r'(?<![a-z])' + word + r'(?![a-z])', text) is not None

    transitions = {state for word, state in (
        ('connecting', State.CONNECTING), ('disconnecting', State.DISCONNECTING),
    ) if has(word)}
    if len(transitions) == 1:
        return transitions.pop()
    if transitions:
        return State.UNKNOWN

    # Hotspot Shield shows "Cancel" while attempting a connection. It must
    # suppress a Connect/Stop marker that may still be on screen during transition.
    if has('cancel'):
        return State.CONNECTING

    connected = has('connected') or has('stop')
    disconnected = has('disconnected') or has('connect')
    if connected == disconnected:
        return State.UNKNOWN
    return State.CONNECTED if connected else State.DISCONNECTED


def target_windows(items):
    """Find Hotspot Shield's main window, not arbitrary windows mentioning it."""
    # The status monitor itself used to be called "Hotspot Shield | وضعیت اتصال".
    # Never treat that title (or a browser/other window) as the VPN window.
    # Prefer the exact title observed in the user's screenshots over generic titles.
    exact = re.compile(r'^hotspot\s+shield\s+vpn\s*[-–—]\s*wifi\s+proxy$', re.I)
    alternate = re.compile(r'^hotspot\s+shield(?:\s+vpn)?$', re.I)
    primary = [item for item in items if exact.fullmatch(item[2].strip())]
    return primary or [item for item in items if alternate.fullmatch(item[2].strip())]

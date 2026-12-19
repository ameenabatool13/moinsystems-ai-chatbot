import re
from enum import Enum


class Intent(str, Enum):
    NORMAL_QUERY = "normal_query"
    SERVICE_INQUIRY = "service_inquiry"
    PRICING_QUOTE = "pricing_quote"
    HIGH_BUYING_INTENT = "high_buying_intent"
    FALLBACK = "fallback"


def detect_intent(message: str) -> Intent:
    text = message.lower()
    if re.search(r"\b(how much|price|pricing|cost|quote|estimate|budget)\b", text):
        return Intent.PRICING_QUOTE
    if re.search(
        r"\b(?:hire|start\s+a\s+project|get\s+started|book\s+(?:a\s+)?call|"
        r"contact\s+me|work\s+with\s+you|send\s+my\s+project\s+information\s+to\s+your\s+team)\b",
        text,
    ):
        return Intent.HIGH_BUYING_INTENT
    if re.search(
        r"\b(service|services|build|develop|development|offer|technology|technologies|"
        r"capabilities|integrat\w*|maintain\w*|deploy\w*|moderniz\w*|provide\w*|design\w*|automate\w*|"
        r"handle|make|create)\b",
        text,
    ):
        return Intent.SERVICE_INQUIRY
    return Intent.NORMAL_QUERY

"""Code, not the model, decides what counts as consent and what the user asked to avoid."""
import re

from services.guardrails import ALIASES, ALLERGENS

YES = re.compile(
    r"\s*(yes|y|yep|yeah|confirm|confirmed|go ahead|place (it|the order|order)|"
    r"haan|ha|haan\s*ji|haanji|haan\s*kar\s*do|kar\s*do|order\s*kar\s*do|"
    r"theek\s*hai|thik\s*hai|chalega|bilkul|ok\s*kar\s*do|ji)"
    r"([ ,]+(please|pls|place it|place the order|go ahead|confirm|kar\s*do|bhaiya))?[.! ]*",
    re.I,
)

_WORD = "(?:" + "|".join(sorted(ALLERGENS | set(ALIASES), key=len, reverse=True)) + r")\b"
_LIST = rf"{_WORD}(?:\s*(?:,|and|or|aur|ya|&)?\s*{_WORD})*"
AVOID = [
    re.compile(rf"\b(?:allergic to|allergy to|no|without|bina)\s+({_LIST})", re.I),
    re.compile(rf"\b({_WORD})[\s-]+(?:free|allergy)\b", re.I),
    re.compile(rf"\b({_LIST})\s+(?:mat\s+daa?lna|nahi\s+chahiye|nhi\s+chahiye|se\s+allergy(?:\s+hai)?)\b", re.I),
]
BUDGET = re.compile(
    r"(?:under|below|within|less than|max|budget(?: of| is)?)\s*(?:₹|rs\.?|inr)?\s*"
    r"(\d{2,6})\b(?!\s*(?:min|mins|minute|minutes|km))|"
    r"(?:₹|rs\.?|inr)?\s*(\d{2,6})\b(?!\s*(?:min|mins|minute|minutes|km|baje))\s*"
    r"(?:rupees?|rs\.?|inr)?\s*(?:ke\s+andar|ke\s+neeche|ke\s+niche|se\s+kam|tak)\b",
    re.I,
)
HINGLISH = re.compile(
    r"[\u0900-\u097F]|"
    r"\b(?:hai|hain|haan|nahi|nhi|kyunki|unmein|mein|kuch|bina|chahiye|"
    r"dikhao|batao|karo|karna|kar\s+do|theek|thik|aap|aapke|ke\s+andar|se\s+kam)\b",
    re.I,
)


def is_yes(message: str) -> bool:
    """The whole message must be a yes. "yes but make it two" is not consent."""
    return bool(YES.fullmatch(message))


def stated_allergens(message: str) -> set[str]:
    words = [w for pattern in AVOID for match in pattern.findall(message)
             for w in re.findall(_WORD, match, re.I)]
    return {a for w in words for a in ALIASES.get(w.lower(), [w.lower()])}


def stated_budget(message: str) -> int | None:
    found = [int(a or b) for a, b in BUDGET.findall(message.replace(",", ""))]
    return found[-1] if found else None


def looks_hinglish(text: str) -> bool:
    return bool(HINGLISH.search(text or ""))

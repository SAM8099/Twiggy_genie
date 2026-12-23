"""Code, not the model, decides what counts as consent and what the user asked to avoid."""
import re

from services.guardrails import ALIASES, ALLERGENS

YES = re.compile(r"\s*(yes|y|yep|yeah|confirm|confirmed|go ahead|place (it|the order|order)|"
                 r"haan|haan kar do)([ ,]+(please|place it|place the order|go ahead|confirm))?[.! ]*", re.I)

_WORD = "(?:" + "|".join(sorted(ALLERGENS | set(ALIASES), key=len, reverse=True)) + r")\b"
_LIST = rf"{_WORD}(?:\s*(?:,|and|or|&)?\s*{_WORD})*"
AVOID = [re.compile(rf"\b(?:allergic to|allergy to|no|without)\s+({_LIST})", re.I),
         re.compile(rf"\b({_WORD})[\s-]+(?:free|allergy)\b", re.I)]
BUDGET = re.compile(r"(?:under|below|within|less than|max|budget(?: of| is)?)\s*(?:₹|rs\.?|inr)?\s*"
                    r"(\d{2,6})\b(?!\s*(?:min|km))", re.I)


def is_yes(message: str) -> bool:
    """The whole message must be a yes. "yes but make it two" is not consent."""
    return bool(YES.fullmatch(message))


def stated_allergens(message: str) -> set[str]:
    words = [w for pattern in AVOID for match in pattern.findall(message)
             for w in re.findall(_WORD, match, re.I)]
    return {a for w in words for a in ALIASES.get(w.lower(), [w.lower()])}


def stated_budget(message: str) -> int | None:
    found = BUDGET.findall(message.replace(",", ""))
    return int(found[-1]) if found else None

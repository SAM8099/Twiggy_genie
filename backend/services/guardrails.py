"""Every safety rule lives here. REST, MCP and Genie all pass through it."""
from datetime import datetime
from zoneinfo import ZoneInfo

from app import config
from services.errors import DomainError

ALLERGENS = {"dairy", "egg", "gluten", "peanut", "shellfish", "soy", "tree_nut"}
ALIASES = {
    "milk": ["dairy"], "lactose": ["dairy"], "doodh": ["dairy"], "dudh": ["dairy"],
    "eggs": ["egg"], "anda": ["egg"], "ande": ["egg"],
    "wheat": ["gluten"], "gehu": ["gluten"], "gehun": ["gluten"], "maida": ["gluten"], "atta": ["gluten"],
    "peanuts": ["peanut"], "groundnut": ["peanut"], "moongfali": ["peanut"], "mungfali": ["peanut"], "singdana": ["peanut"],
    "prawn": ["shellfish"], "prawns": ["shellfish"], "seafood": ["shellfish"], "jhinga": ["shellfish"],
    "soya": ["soy"],
    "nut": ["peanut", "tree_nut"], "nuts": ["peanut", "tree_nut"],
    "tree nut": ["tree_nut"], "tree nuts": ["tree_nut"], "cashew": ["tree_nut"],
    "kaju": ["tree_nut"], "badam": ["tree_nut"], "pista": ["tree_nut"], "akhrot": ["tree_nut"],
}


def normalise_allergens(values: list[str]) -> list[str]:
    """Unknown words are rejected, so a typo never silently disables protection."""
    found: set[str] = set()
    for value in values:
        key = value.strip().lower()
        if key in ALLERGENS:
            found.add(key)
        elif key in ALIASES:
            found.update(ALIASES[key])
        else:
            raise DomainError("unknown_allergen", f"Unknown allergen '{value}'. Use: {sorted(ALLERGENS)}")
    return sorted(found)


def blocked_reason(user, dish) -> str | None:
    hits = sorted(set(dish.allergens) & set(user.allergens))
    if hits:
        return f"contains {', '.join(hits)}"
    if user.diet == "veg" and dish.veg_type != "veg":
        return "not vegetarian"
    if user.diet == "eggetarian" and dish.veg_type not in ("veg", "egg"):
        return "not eggetarian"
    if user.diet == "jain" and not (dish.jain_friendly and dish.veg_type == "veg"):
        return "not Jain-friendly"
    return None


def is_accepting(restaurant, now: datetime | None = None) -> bool:
    """is_open must be true AND the Indian time must be inside open_hours."""
    if not restaurant.is_open:
        return False
    if config.IGNORE_OPEN_HOURS:
        return True
    now = now or datetime.now(ZoneInfo("Asia/Kolkata"))
    start, end = restaurant.open_hours.split("-")
    clock = now.strftime("%H:%M")
    if start <= end:
        return start <= clock < end
    return clock >= start or clock < end  # e.g. 18:00-02:00


def check_orderable(user, restaurant, dish) -> None:
    if restaurant.city != user.city:
        raise DomainError("wrong_city", f"{restaurant.name} does not deliver to {user.city}")
    if not is_accepting(restaurant):
        raise DomainError("restaurant_closed", f"{restaurant.name} is closed")
    reason = blocked_reason(user, dish)
    if reason:
        raise DomainError("blocked_dish", f"{dish.name} {reason}")

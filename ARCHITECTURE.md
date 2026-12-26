# Architecture

```
Web app ── REST/SSE ──> FastAPI routes ──┬──> services ──> database
                            │            │
                       Genie loop ──> /mcp (same server, over HTTP)
MCP clients ───────────────────────> /mcp ──> services
```

## Data model (`database/models.py`)
- `users`: email, Argon2 `password_hash`, `diet`, `allergens` (JSON), `city`, `address`, `lat`/`lng`, `budget`.
- `tokens`: SHA-256 token `hash` → `user_id`.
- `pending_signups`: 1-hour email consent signups (`hash`, profile fields, `expires_at`), purged on expiry/verification.
- `restaurants`: `id`, `name`, `city`, `cuisine`, untrusted `description` (never returned), `lat`/`lng`, `rating`, `open_hours`, `is_open`, `price_band`.
- `dishes`: `id`, `restaurant_id`, `name`, `veg_type`, `jain_friendly`, `spice_level`, `allergens` (JSON), `price`, `prep_minutes`, `rating`.
- `carts`: one per `user_id`, `restaurant_id`, `items` (`{dish_id: qty}`), `version` (incremented on every edit).
- `confirmations`: SHA-256 `hash`, `user_id`, `cart_version`, `total`, `address`, `expires_at`, `used`.
- `orders`: `id`, `user_id`, `restaurant_id`, item snapshot (JSON), `total`, `address`, `created_at`, `cancelled`.
- `chat_sessions`: `user_id`, `history` (JSON), `pending` preview/budget state (JSON).

## Guardrails (services/guardrails.py)
Diet, allergens, city and opening state are checked at add, preview and place. Restaurant
descriptions are never returned by any tool, and no tool can change the address.

## Confirmation id
Random, stored as a hash, tied to user, cart version, total and address, valid 5 minutes,
and consumed by a conditional update so it works once. Orders above ₹2,000 get no id until
`confirm_large_order` is set; above the profile budget, until `acknowledge_over_budget` is set.

## Why code gates the yes
Genie's model is never offered `place_order`. Code calls it only when the next user message
is a plain yes to a waiting preview. The model cannot set the acknowledgement flags either.

**Limit:** an outside MCP client can set the flags and call place_order itself. The server
can prove a preview happened, not that a human agreed.

## Ask or act
The prompt asks for one question when the request is too vague to search or refers to
nothing. This is the model's judgement; the safety rules are code.

## Known limits
- Final replies are not streamed word by word; tool events are.
- A stated allergy is added to the profile permanently. Deterministic text matching supports English and common Hinglish phrases.
- ETA is straight-line distance at 25 km/h plus the longest prep time.
- A user without an address is placed at the centre of their city's restaurants.

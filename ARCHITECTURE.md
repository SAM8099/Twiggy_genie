# Architecture

```
Web app ── REST/SSE ──> FastAPI routes ──┬──> services ──> database
                            │            │
                       Genie loop ──> /mcp (same server, over HTTP)
MCP clients ───────────────────────> /mcp ──> services
```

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

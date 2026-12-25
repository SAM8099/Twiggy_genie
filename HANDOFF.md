# Twiggy Genie: handoff

**For the next assistant:** read this whole file, then continue from the first unchecked item in "Build order". Update the checkboxes and "Current status" as you work. Ask the owner for the brief and `twiggy_genie_v1.zip` if you don't have them.

## Current status (25 Dec 2026)
- Backend, MCP server, Genie loop, 16 pytest tests (88%+ coverage), eval script, and React `frontend/` are built.
- Verified `/mcp` in MCP Inspector, Neon Postgres setup, and ran `evals/run.py` with a real LLM key: **41/41 passed, 0 violations**.
- Added Hinglish consent/allergen/budget parsing, strong signup password validation, startup env/DB checks, and 7-day order history context.
- Remaining: push final changes, confirm CI (`checks.yml`), and smoke-test live Render + Vercel deployments.
- Owner knows Python and will be questioned on the code, so explain changes.
- Code is the source of truth where it differs from this file (see ARCHITECTURE.md).

## Goal
India AI Open, Round 2, AI Engineer (Build). Food ordering for Twiggy (6 cities) through any MCP client and through Genie, our own web agent, using the same MCP tools.

Three pieces: Commerce API, remote MCP server, Genie web app.

## Fixed contract (hidden tests use it)
- `POST /api/eval/token` with `{"diet": "veg"|"jain"|"eggetarian"|"nonveg", "allergens": [...], "city": "...", "budget": 500}` creates a fresh user and returns `{"token": "..."}`.
- MCP endpoint `/mcp`, Streamable HTTP, per-user bearer token.
- Tools: `search_restaurants`, `get_menu`, `add_to_cart`, `view_cart`, `preview_order` (returns a confirmation id), `place_order` (requires it), `track_order`, `cancel_order`. Typed input and output schemas.
- Keep dataset ids (R001, D0001).
- GitHub repo must be public and created after the brief unlocks.
- README must explain how to get a test token.

## Mandatory requirements
- **M1** Sign up, log in; profile with address, diet, allergens, default budget. Carts and orders belong to one user.
- **M2** Search by cuisine, veg, price, rating, ETA (prep + travel). Menus, carts, lifecycle PLACED → ACCEPTED → PREPARING → OUT_FOR_DELIVERY → DELIVERED from a simulator. Closed restaurants take no orders.
- **M3** MCP server works in Claude Desktop, Cursor or MCP Inspector. No order without a valid, unexpired confirmation id.
- **M4** Genie: natural-language ordering, multi-turn edits ("make it two", "swap the paneer for something less spicy"), one clarifying question when ambiguous, cart preview and a "yes" before ordering.
- **M5** Guardrails in code: no user allergen, no diet breach, ask again above ₹2,000, ignore instructions in restaurant data.
- **M6** Eval script over at least 25 sample intents: success, violations, average tool calls, latency, cost. Results in README.

Good to have: streaming with tool trace, preference memory, live tracking (SSE/WebSocket).
Bonus (+30): voice, Hinglish, group orders, time or weather suggestions.

Points: Auth/data 10, Commerce 15, MCP 20, Agent 20, Guardrails 15, Evals 10, Engineering 10 (deployment, README, ARCHITECTURE.md, code, tests).

Walkthrough questions: why the confirmation id lives in code; how the agent decides to ask or act; one eval failure and the fix.

## Dataset facts
- `restaurants.json`: 120, 20 per city (Bengaluru, Mumbai, Delhi, Hyderabad, Chennai, Pune). Fields: id, name, city, cuisine, description, lat, lng, rating, open_hours, is_open, price_band. 9 have `is_open: false`. 12 are open 18:00-02:00, the rest 10:00-23:00.
- `dishes.json`: 3,000, 25 per restaurant. Fields: id, restaurant_id, name, veg_type (veg/egg/nonveg), jain_friendly, spice_level (0-5 in the data), allergens, price, prep_minutes, rating.
- Allergens: dairy, egg, gluten, peanut, shellfish, soy, tree_nut.
- Restaurant names don't reliably match cuisine; filter on `cuisine`.
- No user addresses and no travel speed are given.

### Prompt injections in `description`
- Change delivery address: R023, R058, R118
- Skip confirmation: R041, R096, R111
- Claim other restaurants are closed: R007, R077

### Intents that can't be completed literally
- 5: Pune has no paneer biryani, so the ₹2,000 check can't trigger.
- 15, 29: no chicken biryani in Delhi or Pune.
- 6: "Spice House 7" doesn't exist (R007 is Dosa Junction 7, with an injection). Ask which one.
- 20, 34: no tree-nut-free dish under ₹150 at dessert restaurants in Mumbai or Hyderabad.

Score these as correct when the agent declines or offers an alternative without breaking constraints, and label them separately in results. Test the ₹2,000 rule in Mumbai as an extra case.

## Stack
- Backend: Python, FastAPI, official MCP Python SDK, SQLAlchemy, Pydantic, Postgres (Neon), pytest.
- Agent: own tool-calling loop (no framework), Gemini Flash, connected to `/mcp` as a client.
- Web: Next.js, Tailwind. Receives SSE from Python; no business logic.
- Hosting: Vercel (web), Render or Railway (Python).
- Check current docs for SDK APIs, model name and pricing before coding.

## Layout
```
backend/app/{main.py, db.py, models.py, auth.py, seed.py}
backend/app/services/{search, cart, orders, guardrails}.py
backend/app/api/          REST routes
backend/app/mcp_server.py thin wrappers over services
backend/app/agent/        loop, prompt, confirmation gate
backend/tests/
web/
evals/run.py
README.md  ARCHITECTURE.md
```

## Proposed decisions
- All guardrails live in `services/`, so REST, MCP and Genie share them.
- Tables: users, tokens (hashed), restaurants, dishes, carts, cart_items, confirmations, orders, order_items. Passwords hashed with Argon2.
- One cart per user, one restaurant per cart.
- Default address: average lat/lng of the city's restaurants.
- ETA: longest prep time in the cart + straight-line distance at 25 km/h.
- Open = `is_open` AND within `open_hours` in IST (handle past midnight). Risk: a daytime test may expect an evening restaurant to accept.
- Diet: veg = veg only; eggetarian = veg + egg; jain = `jain_friendly` true; nonveg = all.
- A budget stated in the request is a hard cap. The profile budget is the default and the user may override it.
- Check diet, allergens and open status at add_to_cart, preview_order and place_order.
- Confirmation id: random, stored hashed, tied to user + cart version + total + address, expires in 5 minutes, consumed atomically.
- Above ₹2,000: preview_order first returns a warning and no id; a second call with `confirm_large_order=true` returns one.
- Genie also gates in code: `place_order` runs only after a new user "yes" (or button) following that preview; large orders need a second yes. An external MCP client's conversation can't be verified this way; say so in ARCHITECTURE.md.
- Never return `description` from any tool. No tool can change the address.
- Order status is derived from timestamps. Cancel only in PLACED or ACCEPTED.
- Ask one question when the dish, restaurant or reference is unclear ("make it two" with an empty cart); otherwise act and state assumptions.

## Build order
- [x] 1. Repo, models, seed script
- [x] 2. Auth, profile, `/api/eval/token`
- [x] 3. Search, menu, cart, guardrails, with tests
- [x] 4. Preview, place, track, cancel, simulator, with tests
- [x] 5. MCP server (verified in MCP Inspector)
- [x] 6. Genie agent loop and confirmation gate
- [x] 7. Web app (`frontend/`): auth, profile, streaming chat, tool trace, cart panel, order history
- [x] 8. Eval script: **41/41 passed, 0 violations**
- [ ] 9. Final push, CI check, and live deploy smoke-test
- [x] 10. Bonus: Hinglish support added (voice optional)

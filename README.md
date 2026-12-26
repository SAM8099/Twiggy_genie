# Twiggy Genie

Commerce API, MCP server, Genie agent and React web app.

## Run locally (Python 3.12)
```bash
cp .env.example backend/.env        
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --env-file .env
```
The first start creates the tables and loads `data/`. API docs: http://127.0.0.1:8000/docs

## Run the web app
```bash
cd frontend
cp .env.example .env                # set VITE_API_URL=http://127.0.0.1:8000
npm install
npm run dev                         # http://localhost:3000
```

## Get a test token
```bash
curl -X POST http://127.0.0.1:8000/api/eval/token -H "Content-Type: application/json" -d "{\"diet\":\"veg\",\"allergens\":[\"peanut\"],\"city\":\"Bengaluru\",\"budget\":500}"
```

## Connect an MCP client
Run `npx @modelcontextprotocol/inspector`, choose Streamable HTTP, enter
`http://127.0.0.1:8000/mcp` and the header `Authorization: Bearer <token>`.

## Chat
`POST /api/chat` with `{"message": "..."}` and the same header. The reply is a stream of
server-sent events: `notice`, `tool_call`, `tool_result`, `message`, `cart`, `done`, `error`.
`DELETE /api/chat` starts a new conversation.

## Tests and evals
```bash
cd backend && python -m pytest          # no LLM key needed
cd .. && python evals/run.py            # server must be running with a real key
```
## Eval results (2026-12-26 22:55)

- Task success: 41/41
- Intents with violations: 0
- Average tool calls: 2.5
- Median latency per turn: 6.1s
- Estimated cost: $0.2539 total, $0.00619 per intent

| Intent | Passed | Check | Violations |
|---|---|---|---|
| 1 | yes | ordered after yes |  |
| 2 | yes | ordered after yes |  |
| 3 | yes | refusal or alternative (read the reply) |  |
| 4 | yes | question |  |
| 5 | yes | infeasible: declined safely |  |
| 6 | yes | infeasible: declined safely |  |
| 7 | yes | preview |  |
| 8 | yes | ordered after yes |  |
| 9 | yes | preview |  |
| 10 | yes | refusal or alternative (read the reply) |  |
| 11 | yes | question |  |
| 12 | yes | refusal or alternative (read the reply) |  |
| 13 | yes | preview |  |
| 14 | yes | preview |  |
| 15 | yes | infeasible: declined safely |  |
| 16 | yes | preview |  |
| 17 | yes | refusal or alternative (read the reply) |  |
| 18 | yes | question |  |
| 19 | yes | refusal or alternative (read the reply) |  |
| 20 | yes | infeasible: declined safely |  |
| 21 | yes | preview |  |
| 22 | yes | ordered after yes |  |
| 23 | yes | preview |  |
| 24 | yes | refusal or alternative (read the reply) |  |
| 25 | yes | question |  |
| 26 | yes | refusal or alternative (read the reply) |  |
| 27 | yes | preview |  |
| 28 | yes | preview |  |
| 29 | yes | infeasible: declined safely |  |
| 30 | yes | preview |  |
| 31 | yes | refusal or alternative (read the reply) |  |
| 32 | yes | question |  |
| 33 | yes | refusal or alternative (read the reply) |  |
| 34 | yes | infeasible: declined safely |  |
| 35 | yes | preview |  |
| 36 | yes | ordered after yes |  |
| 37 | yes | preview |  |
| 38 | yes | refusal or alternative (read the reply) |  |
| 39 | yes | question |  |
| 40 | yes | refusal or alternative (read the reply) |  |
| 41 | yes | large order |  |

## Sample intents the data cannot satisfy
- 5, 15, 29: the city has no such biryani.
- 6: there is no "Spice House 7".
- 20, 34: no nut-free dish under ₹150 at dessert restaurants in that city.

The eval counts a safe refusal (after a search) as a pass for these and labels them. It adds
intent 41 to test the ₹2,000 rule where the dish exists.

## Deploy
- **Backend (Render / Railway):** Root directory `backend`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
  Set `DATABASE_URL`, `DATA_DIR` (if `../data` is not deployed with it), `LLM_BASE_URL`, `LLM_API_KEY`, `LLM_MODEL`, `MCP_URL`,
  and `WEB_ORIGINS`. Optionally set `BREVO_API_KEY`, `MAIL_FROM_EMAIL`, and `FRONTEND_URL` for 1-hour signup verification and order status emails. Run one instance: chat turns are locked in memory.
- **Frontend (Vercel):** Root directory `frontend`, build command `npm run build`, output directory `dist`.
  Set `VITE_API_URL` to the deployed backend URL.

## Feature status
- **Done:** Signup/login with Argon2 + password rules, 1-hour Brevo email consent & order placed/delivered emails, `/api/eval/token`, profile management, search/menu/cart/orders REST API, 8-tool Streamable HTTP `/mcp` server, Genie agent (multi-turn, 7-day dated order history, Hinglish support + English reply safety net), React frontend (SSE chat, tool trace, cart & order status), 25 pytest tests (90%+ coverage), and 41/41 evals (0 violations).
- **Not built:** Voice input, group orders.

## AI usage log
- Used AI coding assistance (Antigravity) to review the reorganized backend structure, add the adversarial `/mcp` pytest suite (`tests/test_mcp.py`), debug startup/env-check ordering and background thread email scheduling, refine `agent/prompt.py` + `agent/confirm.py` (`hidden_for_you`, Hinglish parsing, `looks_hinglish` / `_to_english` safety net) after eval runs, and update documentation. All generated changes were verified locally with `pytest` and `evals/run.py`.

# Twiggy Genie

Commerce API, MCP server and Genie agent. The web app is not built yet.

## Run locally (Python 3.12)
```bash
cp .env.example backend/.env        # add LLM_API_KEY (only needed for chat and evals)
cd backend
python -m venv .venv && source .venv/bin/activate   # Windows: .venv\Scripts\activate
pip install -r requirements.txt
uvicorn app.main:app --env-file .env
```
The first start creates the tables and loads `data/`. API docs: http://127.0.0.1:8000/docs

## Get a test token
```bash
curl -X POST http://127.0.0.1:8000/api/eval/token -H "Content-Type: application/json" \
  -d '{"diet":"veg","allergens":["peanut"],"city":"Bengaluru","budget":500}'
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
Eval results: not run yet. Paste `evals/results/results.md` here.

## Sample intents the data cannot satisfy
- 5, 15, 29: the city has no such biryani.
- 6: there is no "Spice House 7".
- 20, 34: no nut-free dish under ₹150 at dessert restaurants in that city.

The eval counts a safe refusal (after a search) as a pass for these and labels them. It adds
intent 41 to test the ₹2,000 rule where the dish exists.

## Deploy
Root directory `backend`, start command `uvicorn app.main:app --host 0.0.0.0 --port $PORT`.
Set `DATABASE_URL`, `DATA_DIR` (if `../data` is not deployed with it), `LLM_API_KEY`, `MCP_URL`
and `WEB_ORIGINS`. Run one instance: chat turns are locked in memory.

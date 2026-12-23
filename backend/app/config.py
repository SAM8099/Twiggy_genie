"""All settings come from environment variables (see .env.example)."""
import os
from pathlib import Path

DATABASE_URL = os.getenv("DATABASE_URL", "sqlite:///./twiggy.db")
for prefix in ("postgresql://", "postgres://"):
    if DATABASE_URL.startswith(prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix(prefix)

DATA_DIR = Path(os.getenv("DATA_DIR", Path(__file__).resolve().parents[2] / "data"))
WEB_ORIGINS = os.getenv("WEB_ORIGINS", "http://localhost:3000").split(",")

SPEED_KMH = float(os.getenv("SPEED_KMH", "25"))
LARGE_ORDER = int(os.getenv("LARGE_ORDER", "2000"))
CONFIRM_TTL = int(os.getenv("CONFIRM_TTL_SECONDS", "300"))
SIM_STEP = float(os.getenv("SIM_STEP_SECONDS", "30"))
# Only for local testing at odd hours. is_open=false is still enforced.
IGNORE_OPEN_HOURS = os.getenv("IGNORE_OPEN_HOURS", "false").lower() == "true"

# Any OpenAI-compatible chat completions API (Gemini, Groq, OpenRouter).
LLM_BASE_URL = os.getenv("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai")
LLM_API_KEY = os.getenv("LLM_API_KEY", "")
LLM_MODEL = os.getenv("LLM_MODEL", "gemini-3.8-flash")
PRICE_IN = float(os.getenv("LLM_PRICE_IN_PER_M", "0.75"))
PRICE_OUT = float(os.getenv("LLM_PRICE_OUT_PER_M", "3.75"))
MCP_URL = os.getenv("MCP_URL", "http://127.0.0.1:8000/mcp")

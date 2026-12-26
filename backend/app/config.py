"""All settings come from environment variables (see .env.example)."""
import os
from pathlib import Path

DATABASE_URL = (os.getenv("DATABASE_URL")).strip()
for prefix in ("postgresql://", "postgres://"):
    if DATABASE_URL.startswith(prefix):
        DATABASE_URL = "postgresql+psycopg://" + DATABASE_URL.removeprefix(prefix)

DATA_DIR = Path(os.getenv("DATA_DIR") or Path(__file__).resolve().parents[2] / "data")
WEB_ORIGINS = [o.strip() for o in (os.getenv("WEB_ORIGINS") or "").split(",") if o.strip()]

SPEED_KMH = float(os.getenv("SPEED_KMH") or "25")
LARGE_ORDER = int(os.getenv("LARGE_ORDER") or "2000")
CONFIRM_TTL = int(os.getenv("CONFIRM_TTL_SECONDS") or "300")
SIM_STEP = float(os.getenv("SIM_STEP_SECONDS") or "30")
# Only for local testing at odd hours. is_open=false is still enforced.
IGNORE_OPEN_HOURS = (os.getenv("IGNORE_OPEN_HOURS")).strip().lower() == "true"

LLM_BASE_URL = os.getenv("LLM_BASE_URL") or None
LLM_API_KEY = os.getenv("LLM_API_KEY") or ""
LLM_MODEL = os.getenv("LLM_MODEL") or None
PRICE_IN = float(os.getenv("LLM_PRICE_IN_PER_M") or "0.75")
PRICE_OUT = float(os.getenv("LLM_PRICE_OUT_PER_M") or "3.75")
MCP_URL = os.getenv("MCP_URL") or None

BREVO_API_KEY = (os.getenv("BREVO_API_KEY") or "").strip()
MAIL_FROM_EMAIL = (os.getenv("MAIL_FROM_EMAIL") or "").strip()
MAIL_FROM_NAME = (os.getenv("MAIL_FROM_NAME") or "Twiggy Genie").strip()
FRONTEND_URL = (os.getenv("FRONTEND_URL") or (WEB_ORIGINS[0] if WEB_ORIGINS else "http://localhost:3000")).rstrip("/")
SIGNUP_TTL_SECONDS = int(os.getenv("SIGNUP_TTL_SECONDS") or "3600")

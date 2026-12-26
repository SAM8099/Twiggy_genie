from urllib.parse import urlparse
from dotenv import dotenv_values
from pathlib import Path

from app import config
from utils.logging import setup_logger

log = setup_logger()

def init_db() -> None:

    from database.config import Base, engine

    where = engine.url.render_as_string(hide_password=True)
    try:
        with engine.connect() as conn:
            existing = set(engine.dialect.get_table_names(conn))
    except Exception as e:
        log.error(f"Database is not reachable")
        raise RuntimeError(f"Database is not reachable ({where}): {type(e).__name__}: {e}") from e
    wanted = set(Base.metadata.tables)
    Base.metadata.create_all(engine)
    if wanted <= existing:
        log.info("Database connected")
    else:
        log.info("Database created")

def _find_example() -> Path | None:

    return next((d / ".env.example" for d in Path(__file__).resolve().parents
                 if (d / ".env.example").exists()), None)

OPTIONAL_KEYS = {"BREVO_API_KEY", "MAIL_FROM_EMAIL", "MAIL_FROM_NAME", "FRONTEND_URL", "SIGNUP_TTL_SECONDS"}


def check_environment_keys() -> list[str]:
    example = _find_example()
    keys = list(dotenv_values(example)) if example else ["LLM_API_KEY"]
    missing = []
    for key in keys:
        if key in OPTIONAL_KEYS:
            continue
        value = getattr(config, key, None)  
        if value is None or (isinstance(value, str) and not value.strip()) or (isinstance(value, list) and not value):  # False is a real value
            missing.append(key)
    log.info("Environment check")
    return missing
        
def startup():
    missing = check_environment_keys()
    if missing:
        log.error(f"Missing environment variables")
        raise RuntimeError(f"Missing environment variables: {', '.join(missing)}")
    else:
        log.info("Environment check passed")
    init_db()
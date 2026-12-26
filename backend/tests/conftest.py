import os
import socket
import tempfile
import threading
import time

_sock = socket.socket()
_sock.bind(("127.0.0.1", 0))
PORT = _sock.getsockname()[1]
_sock.close()
# Set TEST_DATABASE_URL to run the tests on Postgres (use an empty database).
os.environ.update(DATABASE_URL=os.getenv("TEST_DATABASE_URL") or f"sqlite:///{tempfile.mkdtemp()}/t.db",
                  IGNORE_OPEN_HOURS="true",
                  MCP_URL=f"http://127.0.0.1:{PORT}/mcp")
os.environ.setdefault("WEB_ORIGINS", "http://localhost:3000")
os.environ.setdefault("LLM_BASE_URL", "https://generativelanguage.googleapis.com/v1beta/openai")
os.environ.setdefault("LLM_API_KEY", "test-key")
os.environ.setdefault("LLM_MODEL", "gemini-3.8-flash")

import httpx  # noqa: E402
import pytest  # noqa: E402
import uvicorn  # noqa: E402

from app.main import app  # noqa: E402


@pytest.fixture(scope="session")
def server():
    """A real server, so MCP is tested over HTTP exactly as a client uses it."""
    srv = uvicorn.Server(uvicorn.Config(app, port=PORT, log_level="warning"))
    thread = threading.Thread(target=srv.run, daemon=True)
    thread.start()
    while not srv.started and thread.is_alive():
        time.sleep(0.05)
    if not srv.started:
        raise RuntimeError("Test server failed to start")
    yield f"http://127.0.0.1:{PORT}"
    srv.should_exit = True
    thread.join(5)


@pytest.fixture
def new_user(server):
    def make(diet="nonveg", allergens=(), city="Mumbai", budget=500):
        body = {"diet": diet, "allergens": list(allergens), "city": city, "budget": budget}
        token = httpx.post(f"{server}/api/eval/token", json=body).json()["token"]
        return httpx.Client(base_url=server, headers={"Authorization": f"Bearer {token}"})
    return make

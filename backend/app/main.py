from contextlib import asynccontextmanager
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from scripts.seed import seed
from app import config
from app import mcp_server
from api import accounts, chat
from authentication import controller
from api import commerce
from database.config import Session
from services.errors import DomainError
from config import startup


def create_app() -> FastAPI:
    mcp_app = mcp_server.build_app()

    @asynccontextmanager
    async def lifespan(_app):
        startup()
        seed()
        async with mcp_server.mcp.session_manager.run():
            yield

    app = FastAPI(title="Twiggy Commerce API", lifespan=lifespan)

    @app.middleware("http")
    async def require_mcp_token(request: Request, call_next):
        if request.url.path.startswith("/mcp"):
            with Session() as db:
                try:
                    controller.user_for_header(db, request.headers.get("authorization"))
                except DomainError as e:
                    return JSONResponse({"error": e.code, "message": e.message}, status_code=401,
                                        headers={"WWW-Authenticate": "Bearer"})
        return await call_next(request)

    app.add_middleware(CORSMiddleware, allow_origins=config.WEB_ORIGINS,
                       allow_methods=["*"], allow_headers=["*"])

    @app.exception_handler(DomainError)
    async def domain_error(_request, e: DomainError):
        return JSONResponse({"error": e.code, "message": e.message}, status_code=e.status)

    @app.get("/health")
    def health():
        return {"ok": True}

    for module in (accounts, commerce, chat):
        app.include_router(module.router)
    app.mount("/", mcp_app)  # serves /mcp; must come last
    return app


app = create_app()

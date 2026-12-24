import hmac
import logging
from contextlib import asynccontextmanager
from pathlib import Path

from alembic.config import Config
from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import FileResponse, JSONResponse
from fastapi.staticfiles import StaticFiles
from sqlalchemy import text
from starlette.middleware.trustedhost import TrustedHostMiddleware

from alembic import command
from app.api import crawls, misc, projects
from app.api.common import RateLimiter
from app.config import get_settings
from app.crawler.manager import JobManager
from app.db import SessionLocal
from app.schemas import Health

VERSION = "1.0.0"
BACKEND = Path(__file__).resolve().parent.parent
logging.basicConfig(level=logging.INFO, format="%(asctime)s %(levelname)s %(name)s: %(message)s")
logging.getLogger("httpx").setLevel(logging.WARNING)
log = logging.getLogger("openseo")


def migrate() -> None:
    cfg = Config(str(BACKEND / "alembic.ini"))
    cfg.set_main_option("script_location", str(BACKEND / "alembic"))
    command.upgrade(cfg, "head")


@asynccontextmanager
async def lifespan(app: FastAPI):
    migrate()
    recovered = app.state.manager.recover()
    if recovered:
        log.warning("Recovered %s unfinished crawl(s) from a previous run", recovered)
    yield
    await app.state.manager.shutdown()


def create_app() -> FastAPI:
    settings = get_settings()
    app = FastAPI(
        title="TRYONE OpenSEO API",
        version=VERSION,
        docs_url="/api/docs",
        redoc_url=None,
        openapi_url="/api/openapi.json",
        lifespan=lifespan,
    )
    app.state.sessions = SessionLocal
    app.state.manager = JobManager(SessionLocal)
    app.state.limiter = RateLimiter()

    @app.middleware("http")
    async def guard(request: Request, call_next):
        path = request.url.path
        public = ("/api/health", "/api/docs", "/api/openapi.json")
        if settings.api_token and path.startswith("/api/") and path not in public and request.method != "OPTIONS":
            supplied = request.headers.get("authorization", "").removeprefix("Bearer ")
            if not hmac.compare_digest(supplied.encode(), settings.api_token.encode()):
                return JSONResponse({"detail": "Missing or wrong API token"}, 401)
        # Cross-site forms cannot send this content type without a CORS preflight.
        if request.method in ("POST", "PATCH", "PUT") and path.startswith("/api/"):
            if not request.headers.get("content-type", "").startswith("application/json"):
                return JSONResponse({"detail": "Send Content-Type: application/json"}, 415)
        response = await call_next(request)
        response.headers["X-Content-Type-Options"] = "nosniff"
        response.headers["Referrer-Policy"] = "no-referrer"
        response.headers["X-Frame-Options"] = "DENY"
        if path != "/api/docs":
            response.headers["Content-Security-Policy"] = (
                "default-src 'self'; style-src 'self' 'unsafe-inline'; img-src 'self' data:; "
                "object-src 'none'; base-uri 'none'; frame-ancestors 'none'"
            )
        return response

    if settings.origins:
        app.add_middleware(
            CORSMiddleware,
            allow_origins=[o for o in settings.origins if o != "*"],
            allow_methods=["GET", "POST", "PATCH", "DELETE"],
            allow_headers=["Content-Type", "Authorization"],
        )
    app.add_middleware(TrustedHostMiddleware, allowed_hosts=settings.hosts)

    @app.exception_handler(Exception)
    async def unhandled(_request: Request, exc: Exception):
        log.error("Unhandled error", exc_info=exc)
        return JSONResponse({"detail": "Something went wrong on the server. See the server log."}, 500)

    @app.get("/api/health", response_model=Health, tags=["health"])
    def health():
        try:
            with app.state.sessions() as db:
                db.execute(text("SELECT 1"))
            database = "ok"
        except Exception:
            log.exception("database check failed")
            database = "error"
        return Health(status="ok" if database == "ok" else "degraded", database=database, version=VERSION)

    app.include_router(projects.router)
    app.include_router(crawls.router)
    app.include_router(misc.router)

    dist = (BACKEND / settings.frontend_dist).resolve()
    if (dist / "index.html").exists():
        app.mount("/assets", StaticFiles(directory=dist / "assets"), name="assets")

        @app.get("/{path:path}", include_in_schema=False)
        def spa(path: str):
            if path.startswith("api/"):
                return JSONResponse({"detail": "Not found"}, 404)
            file = (dist / path).resolve()
            return FileResponse(file if file.is_file() and file.is_relative_to(dist) else dist / "index.html")

    return app


app = create_app()

# api/app/main.py
import asyncio
import logging
import signal
from fastapi import FastAPI, Request, Response
from fastapi.responses import JSONResponse
from prometheus_client import make_asgi_app, Counter, Histogram
from starlette.middleware.cors import CORSMiddleware
from .config import settings
from . import routes
from .db import init_db, get_engine
from .logging_config import configure_logging

# Import demo user helper (only used in dev startup)
from .auth import create_demo_user_if_missing

logger = logging.getLogger(__name__)

# Prometheus metrics (process-local registry, easy to scrape)
REQUEST_COUNT = Counter("api_http_requests_total", "Total HTTP requests")
REQUEST_LATENCY = Histogram("api_http_request_latency_seconds", "HTTP request latency seconds")

app = FastAPI(title=settings.APP_NAME, debug=settings.DEBUG)

# Mount Prometheus ASGI app at /metrics
prom_app = make_asgi_app()
app.mount(settings.PROMETHEUS_METRICS_PATH, prom_app)

# Register routes from routes.py (will be implemented separately)
app.include_router(routes.router)

# Basic CORS for dashboard usage (adjust origins in production)
app.add_middleware(
    CORSMiddleware,
    allow_origins=["*"],  # [POTENTIAL HALLUCINATION] allow all for dev; restrict in prod
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)

# graceful shutdown helpers
shutdown_event = asyncio.Event()

def _handle_exit_signal():
    logger.info("Received exit signal, setting shutdown event.")
    shutdown_event.set()

@app.on_event("startup")
async def on_startup():
    configure_logging(level=settings.LOG_LEVEL)
    logger.info("Starting up app...")
    await init_db()  # create tables / prepare DB

    # Create demo user in development mode for convenience
    # This is intentionally guarded so demo user is not created in prod.
    try:
        if settings.ENV and settings.ENV.lower() == "development":
            logger.info("Development environment detected; ensuring demo user exists.")
            # create_demo_user_if_missing is async and idempotent
            await create_demo_user_if_missing()
            logger.info("Demo user ensured (if missing).")
    except Exception as exc:
        # log but do not fail startup because demo user creation should be best-effort
        logger.exception("Failed to ensure demo user: %s", exc)

    # install signal handlers for graceful shutdown (works with uvicorn)
    loop = asyncio.get_event_loop()
    for sig in (signal.SIGINT, signal.SIGTERM):
        try:
            loop.add_signal_handler(sig, _handle_exit_signal)
        except NotImplementedError:
            # Some environments (like Windows) may not support add_signal_handler
            pass
    logger.info("Startup complete.")

@app.on_event("shutdown")
async def on_shutdown():
    logger.info("Shutting down app...")
    # close DB engine
    engine = get_engine()
    await engine.dispose()
    logger.info("Shutdown complete.")

# Simple health endpoint
@app.get("/health")
async def health():
    REQUEST_COUNT.inc()
    return {"status": "ok", "app": settings.APP_NAME}

# Example middleware to count and time requests
@app.middleware("http")
async def metrics_middleware(request: Request, call_next):
    REQUEST_COUNT.inc()
    with REQUEST_LATENCY.time():
        response = await call_next(request)
    return response

# Global exception handler (structured JSON)
@app.exception_handler(Exception)
async def generic_exception_handler(request: Request, exc: Exception):
    logger.exception("Unhandled exception: %s", exc)
    return JSONResponse(status_code=500, content={"error": "internal_server_error"})

# Root
@app.get("/")
async def root():
    return {"app": settings.APP_NAME, "env": settings.ENV}

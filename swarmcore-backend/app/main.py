from contextlib import asynccontextmanager
import logging
import threading
import uuid
from apscheduler.schedulers.background import BackgroundScheduler
from fastapi import FastAPI, HTTPException, Request
from fastapi.exceptions import RequestValidationError
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import HTMLResponse, JSONResponse

from app.agents import orchestrator
from app.auth import AppError
from app.config import get_settings
from app.database import Base, SessionLocal, engine
from app.routers import router as api_router
from app.seed import seed_database

logging.basicConfig(
    level=logging.INFO,
    format="%(asctime)s [%(levelname)s] %(name)s: %(message)s",
)
logger = logging.getLogger("swarmcore.main")
settings = get_settings()

scheduler = BackgroundScheduler(timezone="UTC")
_init_lock = threading.Lock()
_db_initialized = False


def ensure_db_initialized() -> None:
    """Idempotently create tables and seed demo records (handles serverless cold starts without lifespan)."""
    global _db_initialized
    if _db_initialized:
        return
    with _init_lock:
        if _db_initialized:
            return
        Base.metadata.create_all(bind=engine)
        if settings.SEED_ON_STARTUP:
            with SessionLocal() as db:
                res = seed_database(db)
                logger.info("Startup seed check: %s", res)
        _db_initialized = True


def _scheduled_fleet_tick() -> None:
    if not settings.SIMULATE_FLEET:
        return
    with SessionLocal() as db:
        orchestrator.fleet_tracker.step_simulation(db, step_fraction=0.05)


def _scheduled_swarm_cycle() -> None:
    if not orchestrator.autonomous_mode:
        return
    with SessionLocal() as db:
        orchestrator.run_cycle(db)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    ensure_db_initialized()

    if settings.ENABLE_SCHEDULER:
        if not scheduler.running:
            scheduler.add_job(_scheduled_fleet_tick, "interval", seconds=4, id="fleet_sim", replace_existing=True)
            scheduler.add_job(
                _scheduled_swarm_cycle,
                "interval",
                seconds=max(10, settings.AGENT_INTERVAL_SECONDS),
                id="swarm_cycle",
                replace_existing=True,
            )
            scheduler.start()
            logger.info("APScheduler started (fleet tick=4s, swarm cycle=%ss)", max(10, settings.AGENT_INTERVAL_SECONDS))
    try:
        yield
    finally:
        if scheduler.running:
            scheduler.shutdown(wait=False)


app = FastAPI(
    title="SwarmCore API",
    description="Autonomous Emergency Response & Supply Chain Logistics Swarm Backend",
    version="1.0.0",
    docs_url="/docs",
    redoc_url="/redoc",
    lifespan=lifespan,
)

@app.middleware("http")
async def add_request_id(request: Request, call_next):
    if not _db_initialized:
        ensure_db_initialized()
    req_id = request.headers.get("X-Request-ID") or str(uuid.uuid4())
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    return response


app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_origin_regex=settings.cors_origin_regex,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.exception_handler(AppError)
async def app_error_handler(_request: Request, exc: AppError) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": exc.code, "message": exc.message}},
    )


@app.exception_handler(HTTPException)
async def http_exception_handler(_request: Request, exc: HTTPException) -> JSONResponse:
    return JSONResponse(
        status_code=exc.status_code,
        content={"error": {"code": f"HTTP_{exc.status_code}", "message": str(exc.detail)}},
    )


@app.exception_handler(RequestValidationError)
async def validation_exception_handler(_request: Request, exc: RequestValidationError) -> JSONResponse:
    first = exc.errors()[0] if exc.errors() else {}
    loc = ".".join(str(x) for x in first.get("loc", []))
    msg = f"Validation error at '{loc}': {first.get('msg', 'invalid input')}"
    return JSONResponse(
        status_code=422,
        content={"error": {"code": "VALIDATION_ERROR", "message": msg}},
    )


@app.exception_handler(Exception)
async def unhandled_exception_handler(_request: Request, exc: Exception) -> JSONResponse:
    logger.exception("Unhandled error: %s", exc)
    return JSONResponse(
        status_code=500,
        content={"error": {"code": "INTERNAL_ERROR", "message": "An unexpected server error occurred."}},
    )


@app.get("/", response_class=HTMLResponse, include_in_schema=False)
def root_page() -> str:
    return """<!DOCTYPE html>
<html lang="en">
<head>
  <meta charset="UTF-8" />
  <meta name="viewport" content="width=device-width, initial-scale=1.0" />
  <title>SwarmCore API</title>
  <style>
    body { font-family: system-ui, -apple-system, sans-serif; background: #0f172a; color: #f8fafc; display: flex; min-height: 100vh; align-items: center; justify-content: center; margin: 0; }
    .card { background: #1e293b; border: 1px solid #334155; border-radius: 14px; padding: 2rem; max-width: 480px; box-shadow: 0 20px 40px rgba(0,0,0,0.35); }
    h1 { margin-top: 0; font-size: 1.5rem; color: #38bdf8; }
    p { color: #cbd5e1; line-height: 1.6; }
    .links { display: flex; gap: 0.75rem; margin-top: 1.25rem; flex-wrap: wrap; }
    a { background: #0284c7; color: #fff; text-decoration: none; padding: 0.6rem 1rem; border-radius: 8px; font-weight: 600; font-size: 0.9rem; }
    a.sec { background: #334155; }
  </style>
</head>
<body>
  <div class="card">
    <h1>SwarmCore API is running</h1>
    <p>Autonomous Emergency Response &amp; Supply Chain Logistics Swarm backend service.</p>
    <div class="links">
      <a href="/docs">Open Swagger Docs (/docs)</a>
      <a class="sec" href="/api/v1/health">Health Check (/api/v1/health)</a>
    </div>
  </div>
</body>
</html>"""


app.include_router(api_router)

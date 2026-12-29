"""FastAPI application entrypoint for PRISON360."""

from contextlib import asynccontextmanager
import uuid

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse

from app.api.integration_router import integration_router
from app.api.annotations_router import annotations_router
from app.api.prisoners_router import prisoners_router
from app.api.router import api_router, ws_router
from app.api.visits_router import visits_router, visits_ws_router
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine, ensure_additive_columns
from app.core.logging import configure_logging, get_logger
from app.db_seed import seed_database
from app.models import annotations as _annotations_models  # noqa: F401

settings = get_settings()
configure_logging(debug=settings.app_debug)
logger = get_logger("prison360.main")


@asynccontextmanager
async def lifespan(_app: FastAPI):
    logger.info("startup_begin", app=settings.app_name, env=settings.app_env, sqlite=settings.is_sqlite)
    if settings.app_env.lower() == "production" and settings.secret_key.startswith("replace-with-"):
        logger.warning("insecure_default_secret_key", msg="SECRET_KEY is using the default placeholder; set a strong random SECRET_KEY before production exposure.")
    Base.metadata.create_all(bind=engine)
    ensure_additive_columns()
    db = SessionLocal()
    try:
        seed_database(db)
    finally:
        db.close()
    logger.info("startup_complete")
    yield
    logger.info("shutdown_complete")


app = FastAPI(
    title="PRISON360 API",
    description=(
        "AI-Powered Prison Voice Intelligence & Real-Time Threat Detection Platform "
        "(District Innovation Hackathon 2026 — Problem Statement 7). "
        "Decision-support only; human officer verification is mandatory."
    ),
    version="0.1.0",
    lifespan=lifespan,
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_origin_regex=r"^https?://(localhost|127\.0\.0\.1|192\.168\.\d+\.\d+|10\.\d+\.\d+\.\d+|172\.\d+\.\d+\.\d+)(:\d+)?$",
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.middleware("http")
async def security_and_request_id_middleware(request: Request, call_next):
    req_id = request.headers.get("X-Request-ID") or uuid.uuid4().hex[:12]
    request.state.request_id = req_id
    response = await call_next(request)
    response.headers["X-Request-ID"] = req_id
    response.headers["X-Content-Type-Options"] = "nosniff"
    response.headers["X-Frame-Options"] = "DENY"
    response.headers["Referrer-Policy"] = "strict-origin-when-cross-origin"
    return response


@app.exception_handler(Exception)
async def unhandled_exception_handler(request: Request, exc: Exception):
    req_id = getattr(request.state, "request_id", None)
    logger.error("unhandled_exception", request_id=req_id, path=request.url.path, error_type=type(exc).__name__)
    return JSONResponse(
        status_code=500,
        content={"detail": "Internal server error.", "request_id": req_id},
    )

app.include_router(api_router, prefix=settings.api_v1_prefix)
app.include_router(prisoners_router, prefix=settings.api_v1_prefix)
app.include_router(visits_router, prefix=settings.api_v1_prefix)
app.include_router(annotations_router, prefix=settings.api_v1_prefix)
app.include_router(ws_router, prefix=settings.api_v1_prefix)
app.include_router(visits_ws_router, prefix=settings.api_v1_prefix)
app.include_router(integration_router)


@app.get("/", tags=["Health"])
def root():
    return {
        "product": "PRISON360",
        "tagline": "Listen. Understand. Detect. Verify.",
        "status": "operational",
        "docs": "/docs",
        "api_prefix": settings.api_v1_prefix,
    }


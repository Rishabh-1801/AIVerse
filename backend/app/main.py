from __future__ import annotations

from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from starlette.middleware.base import BaseHTTPMiddleware

from app.api import admin, auth, benchmarks, comparison, dashboard, datasets, evaluations, experiments, models, prompts, rag, reports
from app.core.config import get_settings
from app.core.database import Base, SessionLocal, engine
from app.core.logging import RequestContextMiddleware, configure_logging, logger
from app.models import entities  # noqa: F401
from app.services.seed import seed_initial_data

settings = get_settings()
configure_logging(debug=settings.DEBUG)


@asynccontextmanager
async def lifespan(_app: FastAPI):
    settings.validate_production_security()
    settings.ensure_dirs()
    Base.metadata.create_all(bind=engine)
    db = SessionLocal()
    try:
        seed_initial_data(db)
    finally:
        db.close()
    logger.info("AIVerse backend ready (db=%s)", "sqlite" if settings.is_sqlite else "postgresql")
    yield


class SecurityHeadersMiddleware(BaseHTTPMiddleware):
    async def dispatch(self, request: Request, call_next):
        response = await call_next(request)
        response.headers.setdefault("X-Content-Type-Options", "nosniff")
        response.headers.setdefault("X-Frame-Options", "DENY")
        response.headers.setdefault("Referrer-Policy", "strict-origin-when-cross-origin")
        response.headers.setdefault("Permissions-Policy", "camera=(), microphone=(), geolocation=()")
        return response


app = FastAPI(
    title=settings.APP_NAME,
    version="1.0.0",
    description="Enterprise-grade AI Model Research, Benchmarking, Hallucination Detection & RAG Evaluation Platform.",
    lifespan=lifespan,
    docs_url=None if settings.is_production else "/docs",
    redoc_url=None if settings.is_production else "/redoc",
    openapi_url=None if settings.is_production else "/openapi.json",
)

app.add_middleware(SecurityHeadersMiddleware)
app.add_middleware(RequestContextMiddleware)
app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health", tags=["Health"])
def health_check() -> dict:
    return {"status": "ok", "service": "aiverse-backend", "version": "1.0.0"}


prefix = settings.API_PREFIX
app.include_router(auth.router, prefix=prefix)
app.include_router(dashboard.router, prefix=prefix)
app.include_router(models.router, prefix=prefix)
app.include_router(comparison.router, prefix=prefix)
app.include_router(datasets.router, prefix=prefix)
app.include_router(prompts.router, prefix=prefix)
app.include_router(experiments.router, prefix=prefix)
app.include_router(evaluations.router, prefix=prefix)
app.include_router(rag.router, prefix=prefix)
app.include_router(benchmarks.router, prefix=prefix)
app.include_router(reports.router, prefix=prefix)
app.include_router(admin.router, prefix=prefix)

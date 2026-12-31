from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware
from app.api.v1.routes import router as api_v1_router
from app.core.config import settings
from app.database.base import Base
from app.database.session import engine

# Ensure database tables exist on startup (use Alembic migrations in production)
Base.metadata.create_all(bind=engine)

app = FastAPI(
    title=settings.APP_NAME,
    version=settings.APP_VERSION,
    description=(
        "AI Model Reliability, Observability & Monitoring Platform. "
        "Monitors latency, errors, token usage, configurable cost estimates, "
        "benchmark evaluations, drift detection, incidents, alerts, and tamper-evident audit logs."
    ),
)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origin_list,
    allow_credentials=True,
    allow_methods=["*"],
    allow_headers=["*"],
)


@app.get("/health")
def health_check():
    return {
        "status": "ok",
        "service": settings.APP_NAME,
        "version": settings.APP_VERSION,
        "database_dialect": "sqlite" if settings.is_sqlite else "postgresql",
    }


app.include_router(api_v1_router)

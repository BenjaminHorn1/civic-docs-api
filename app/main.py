"""FastAPI application factory and route composition."""

from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import __version__
from app.config import get_settings
from app.database import Base, engine
from app.routers import applications, audit_events, documents, health


@asynccontextmanager
async def lifespan(_app: FastAPI) -> AsyncIterator[None]:
    settings = get_settings()
    if settings.auto_create_db:
        Base.metadata.create_all(bind=engine)
    yield


settings = get_settings()
app = FastAPI(
    title=settings.app_name,
    version=__version__,
    summary="Traceable document applications with role-based workflows",
    description=(
        "A portfolio API using synthetic data. Send X-Actor-Id and X-Actor-Role "
        "headers to exercise student, reviewer, and admin permissions."
    ),
    lifespan=lifespan,
)

app.include_router(health.router)
app.include_router(applications.router)
app.include_router(documents.router)
app.include_router(audit_events.router)


@app.get("/", tags=["service"])
def service_info() -> dict[str, str]:
    return {
        "service": settings.app_name,
        "version": __version__,
        "docs": "/docs",
        "health": "/health",
    }

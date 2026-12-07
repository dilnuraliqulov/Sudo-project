import logging
from collections.abc import AsyncIterator
from contextlib import asynccontextmanager

from fastapi import FastAPI, Request
from fastapi.middleware.cors import CORSMiddleware
from fastapi.responses import JSONResponse
from sqlalchemy.exc import OperationalError
from sqlalchemy.exc import TimeoutError as PoolTimeoutError

from app import __version__, models  # noqa: F401  (models registers tables on Base.metadata)
from app.api.routes import api_router
from app.core.config import settings
from app.db.base import Base
from app.db.session import SessionLocal, create_missing_indexes, engine
from app.seed import seed_demo_data

logger = logging.getLogger(__name__)
_BUSY_DETAIL = "The server is busy right now. Please try again in a few seconds."


@asynccontextmanager
async def lifespan(_: FastAPI) -> AsyncIterator[None]:
    # Creates missing tables only; it does not alter existing ones.
    # Replace with Alembic migrations once the schema starts changing.
    Base.metadata.create_all(bind=engine)
    create_missing_indexes(engine)
    if settings.seed_demo_data:
        with SessionLocal() as db:
            seed_demo_data(db)
    yield


app = FastAPI(title=settings.app_name, version=__version__, lifespan=lifespan)

app.add_middleware(
    CORSMiddleware,
    allow_origins=settings.cors_origins,
    allow_methods=["*"],
    allow_headers=["*"],
)

app.include_router(api_router, prefix="/api")


def _busy_response() -> JSONResponse:
    return JSONResponse(
        status_code=503, content={"detail": _BUSY_DETAIL}, headers={"Retry-After": "2"}
    )


@app.exception_handler(PoolTimeoutError)
async def pool_timeout_handler(_: Request, exc: PoolTimeoutError) -> JSONResponse:
    """All database connections stayed busy for the whole pool timeout."""
    logger.warning("Connection pool exhausted: %s", exc)
    return _busy_response()


@app.exception_handler(OperationalError)
async def operational_error_handler(_: Request, exc: OperationalError) -> JSONResponse:
    """A SQLite write lock that did not free up within the busy timeout is a 503, not a 500."""
    message = str(exc.orig).lower()
    if "database is locked" in message or "database table is locked" in message:
        logger.warning("Database busy: %s", exc.orig)
        return _busy_response()
    logger.exception("Database error")
    return JSONResponse(status_code=500, content={"detail": "Internal server error"})


@app.get("/api/health", tags=["health"])
def health() -> dict[str, str]:
    return {"status": "ok", "version": __version__}

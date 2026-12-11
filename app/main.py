"""FastAPI app instance, lifespan startup, and router registration."""

from contextlib import asynccontextmanager

from fastapi import FastAPI

from app import models as _models  # noqa: F401
from app.database import Base, engine
from app.routes import router


@asynccontextmanager
async def lifespan(_app: FastAPI):
    """Initialize SQLite database tables on application startup."""
    Base.metadata.create_all(bind=engine)
    yield


app = FastAPI(
    title="ListenLog",
    description="Track media items, listening progress updates, and listening stats.",
    version="0.1.0",
    lifespan=lifespan,
)

app.include_router(router)


@app.get("/", tags=["Health"])
def read_root() -> dict[str, str]:
    """Health check endpoint."""
    return {"status": "ok", "app": "ListenLog"}

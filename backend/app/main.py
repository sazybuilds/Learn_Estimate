from fastapi import FastAPI
from fastapi.middleware.cors import CORSMiddleware

from . import models  # noqa: F401  (register tables)
from . import config
from .db import Base, engine
from .routers.api import router

# MVP: create tables on startup. Replace with Alembic migrations before production.
Base.metadata.create_all(engine)

app = FastAPI(title="Learn / Estimate API")
app.add_middleware(
    CORSMiddleware,
    allow_origins=config.CORS_ORIGINS,
    allow_methods=["*"],
    allow_headers=["*"],
)
app.include_router(router, prefix="/api")


@app.get("/health")
def health():
    return {"ok": True}

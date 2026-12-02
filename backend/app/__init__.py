"""Package initialization for VeriKnow AI backend."""

from fastapi import FastAPI


def init_db(app: FastAPI):
    """Register startup hook to create database tables."""
    from .db import Base, engine

    @app.on_event("startup")
    async def startup_event():
        Base.metadata.create_all(bind=engine)


__all__ = ["init_db"]

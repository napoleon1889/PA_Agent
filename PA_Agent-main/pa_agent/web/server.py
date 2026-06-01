"""FastAPI app factory for PA Agent Web UI."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.staticfiles import StaticFiles

STATIC_DIR: Path = Path(__file__).parent / "static"


def create_app() -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(title="PA Agent Web", version="1.0.0")

    # Mount static files
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def root() -> dict[str, str]:
        """Root health-check endpoint."""
        return {"message": "PA Agent Web UI"}

    return app

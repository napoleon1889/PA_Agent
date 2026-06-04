"""FastAPI app factory for PA Agent Web UI."""
from __future__ import annotations

from pathlib import Path

from fastapi import FastAPI
from fastapi.responses import FileResponse
from fastapi.staticfiles import StaticFiles

from pa_agent.web.api import analysis as analysis_api
from pa_agent.web.api import data as data_api
from pa_agent.web.api import debug as debug_api
from pa_agent.web.api import decision_tree as dt_api
from pa_agent.web.api import ledger as ledger_api
from pa_agent.web.api import records as records_api
from pa_agent.web.api import settings as settings_api
from pa_agent.web.api import stream as stream_api
from pa_agent.web.service.analysis_service import AnalysisService
from pa_agent.web.service.data_service import DataService

STATIC_DIR: Path = Path(__file__).parent / "static"


def create_app(
    data_service: DataService | None = None,
    analysis_service: AnalysisService | None = None,
    ledger: object | None = None,
) -> FastAPI:
    """Create and configure the FastAPI application."""
    app = FastAPI(title="PA Agent Web", version="1.0.0")
    app.state.data_service = data_service
    app.state.analysis_service = analysis_service
    app.state.ledger = ledger

    app.include_router(data_api.router)
    app.include_router(stream_api.router)
    app.include_router(analysis_api.router)
    app.include_router(settings_api.router)
    app.include_router(ledger_api.router)
    app.include_router(records_api.router)
    app.include_router(debug_api.router)
    app.include_router(dt_api.router)

    # Mount static files
    app.mount("/static", StaticFiles(directory=STATIC_DIR), name="static")

    @app.get("/")
    async def root() -> FileResponse:
        """Serve the main HTML page."""
        return FileResponse(STATIC_DIR / "index.html")

    return app

"""Web UI entry point — bootstrap AppContext and start Uvicorn."""
from __future__ import annotations

import uvicorn

from pa_agent.app_context import AppContext
from pa_agent.web.server import create_app
from pa_agent.web.service.data_service import DataService
from pa_agent.web.service.analysis_service import AnalysisService
from pa_agent.orchestrator.two_stage import TwoStageOrchestrator


def main(host: str = "0.0.0.0", port: int = 8080) -> None:
    """Bootstrap the application context and launch the FastAPI web server."""
    ctx = AppContext.bootstrap()
    data_service = DataService(
        ctx.data_source,
        symbol=ctx.settings.general.last_symbol,
        timeframe=ctx.settings.general.last_timeframe,
        settings=ctx.settings,
    )

    # Wire real orchestrator if all dependencies are available
    orchestrator = None
    if ctx.client is not None:
        orchestrator = TwoStageOrchestrator(
            client=ctx.client,
            assembler=ctx.assembler,
            router=ctx.router,
            validator=ctx.validator,
            pending_writer=ctx.pending_writer,
            exp_reader=ctx.exp_reader,
            settings=ctx.settings,
        )

    analysis_service = AnalysisService(
        orchestrator=orchestrator,
        data_service=data_service,
        ledger=ctx.ledger,
        client=ctx.client,
        assembler=ctx.assembler,
        pending_writer=ctx.pending_writer,
        settings=ctx.settings,
    )
    app = create_app(data_service=data_service, analysis_service=analysis_service, ledger=ctx.ledger)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()

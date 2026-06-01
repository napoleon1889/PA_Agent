"""Analysis API endpoints."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator

from fastapi import APIRouter, HTTPException, Request
from fastapi.responses import StreamingResponse
from pydantic import BaseModel

from pa_agent.web.service.analysis_service import AnalysisService

router = APIRouter(prefix="/api/analysis")


class SubmitRequest(BaseModel):
    """Request body for analysis submission."""

    bar_count: int = 80
    stance: str = "balanced"


async def _event_stream(
    service: AnalysisService, req: SubmitRequest
) -> AsyncIterator[str]:
    """Yield SSE events from the analysis service."""
    async for event in service.submit(req.bar_count, req.stance):
        yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"


@router.post("/submit")
async def submit(request: Request, req: SubmitRequest) -> StreamingResponse:
    """Submit an analysis request and receive results via SSE."""
    service: AnalysisService | None = getattr(
        request.app.state, "analysis_service", None
    )
    if service is None:
        raise HTTPException(
            status_code=503, detail="Analysis service not initialized"
        )
    return StreamingResponse(
        _event_stream(service, req),
        media_type="text/event-stream",
    )

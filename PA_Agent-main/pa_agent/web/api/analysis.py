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
    incremental: bool = False
    incremental_new_bars: int | None = None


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

    previous_record = None
    incremental_new_bar_count = None
    if req.incremental:
        previous_record = service.previous_record
        if previous_record is None:
            raise HTTPException(
                status_code=400, detail="No previous analysis record available for incremental analysis"
            )
        incremental_new_bar_count = req.incremental_new_bars

    async def _event_stream() -> AsyncIterator[str]:
        async for event in service.submit(
            req.bar_count,
            req.stance,
            is_disconnected=request.is_disconnected,
            previous_record=previous_record,
            incremental_new_bar_count=incremental_new_bar_count,
        ):
            yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
    )


class FollowupRequest(BaseModel):
    """Request body for follow-up chat."""

    text: str


@router.post("/followup")
async def followup(request: Request, req: FollowupRequest) -> StreamingResponse:
    """Send a follow-up message and receive the reply via SSE."""
    service: AnalysisService | None = getattr(
        request.app.state, "analysis_service", None
    )
    if service is None:
        raise HTTPException(
            status_code=503, detail="Analysis service not initialized"
        )

    async def _event_stream() -> AsyncIterator[str]:
        async for event in service.followup(
            req.text,
            is_disconnected=request.is_disconnected,
        ):
            yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
    )

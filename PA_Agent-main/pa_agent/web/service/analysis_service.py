"""Service layer for AI analysis."""
from __future__ import annotations

import asyncio
from typing import AsyncIterator


class AnalysisService:
    """Placeholder for AI analysis orchestration.

    Will be wired to TwoStageOrchestrator in a later task.
    """

    def __init__(self, orchestrator: object | None = None) -> None:
        self._orch = orchestrator

    async def submit(self, bar_count: int, stance: str) -> AsyncIterator[dict]:
        """Yield mock analysis events."""
        yield {"event": "stage1_reasoning", "text": "Analyzing market structure..."}
        await asyncio.sleep(0.1)
        yield {
            "event": "stage1_result",
            "diagnosis": "Bullish trend",
            "direction_prob": 0.75,
        }
        await asyncio.sleep(0.1)
        yield {"event": "stage2_content", "text": "Entry at support..."}
        await asyncio.sleep(0.1)
        yield {
            "event": "stage2_decision",
            "order_type": "限价单",
            "order_direction": "做多",
            "entry_price": 1215.0,
            "take_profit_price": 1230.0,
            "stop_loss_price": 1205.0,
        }
        yield {"event": "done"}

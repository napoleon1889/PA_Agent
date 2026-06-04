"""Service layer for AI analysis — bridges sync TwoStageOrchestrator to async SSE."""
from __future__ import annotations

import asyncio
from collections.abc import AsyncIterator, Awaitable, Callable
from typing import TYPE_CHECKING

from pa_agent.util.threading import CancelToken, OrchestratorEvent

if TYPE_CHECKING:
    from pa_agent.orchestrator.two_stage import TwoStageOrchestrator
    from pa_agent.web.service.data_service import DataService


class AnalysisService:
    """Bridges the synchronous TwoStageOrchestrator to async SSE events."""

    def __init__(
        self,
        orchestrator: "TwoStageOrchestrator" | None = None,
        data_service: "DataService" | None = None,
        ledger: object | None = None,
        client: object | None = None,
        assembler: object | None = None,
        pending_writer: object | None = None,
        settings: object | None = None,
    ) -> None:
        self._orch = orchestrator
        self._data_service = data_service
        self._ledger = ledger
        self._client = client
        self._assembler = assembler
        self._pending_writer = pending_writer
        self._settings = settings
        self._previous_record: "pa_agent.records.schema.AnalysisRecord | None" = None
        self._chat_session: object | None = None

    @property
    def previous_record(self) -> "pa_agent.records.schema.AnalysisRecord | None":
        """Return the most recent successful analysis record, or None."""
        return self._previous_record

    async def submit(
        self,
        bar_count: int,
        stance: str,
        *,
        cancel_check_interval: float = 0.5,
        is_disconnected: Callable[[], Awaitable[bool]] | None = None,
        previous_record: "pa_agent.records.schema.AnalysisRecord | None" = None,
        incremental_new_bar_count: int | None = None,
    ) -> AsyncIterator[dict]:
        """Yield SSE-compatible events from the two-stage analysis pipeline.

        If *orchestrator* is None, falls back to mock events (for testing without
        a real AI backend).
        """
        if self._orch is None:
            async for ev in self._mock_submit(bar_count, stance):
                yield ev
            return

        if self._data_service is None:
            yield {"event": "error", "message": "Data service not configured"}
            return

        frame = self._data_service.get_frame(bar_count)
        if frame is None:
            yield {"event": "error", "message": "Data not ready — no KlineFrame available"}
            return

        event_queue: asyncio.Queue[dict | None] = asyncio.Queue()
        cancel_token = CancelToken()
        loop = asyncio.get_running_loop()

        # Start cancel watcher
        watcher_task = asyncio.create_task(
            self._cancel_watcher(cancel_token, is_disconnected, cancel_check_interval)
        )

        # Run orchestrator in executor
        executor_task = loop.run_in_executor(
            None,
            self._run_sync,
            frame,
            cancel_token,
            event_queue,
            loop,
            bar_count,
            stance,
            previous_record,
            incremental_new_bar_count,
        )

        try:
            while True:
                event = await event_queue.get()
                if event is None:
                    break
                yield event
        finally:
            cancel_token.set()
            watcher_task.cancel()
            try:
                await watcher_task
            except asyncio.CancelledError:
                pass
            if not executor_task.done():
                executor_task.cancel()
            try:
                await executor_task
            except asyncio.CancelledError:
                pass

    # ── Internal helpers ──────────────────────────────────────────────────────

    async def _cancel_watcher(
        self,
        cancel_token: CancelToken,
        is_disconnected: Callable[[], Awaitable[bool]] | None,
        interval: float,
    ) -> None:
        """Periodically check if the client disconnected; if so, signal cancellation."""
        try:
            while True:
                await asyncio.sleep(interval)
                if cancel_token.is_set():
                    return
                if is_disconnected is not None and await is_disconnected():
                    cancel_token.set()
                    return
        except asyncio.CancelledError:
            return

    def _run_sync(
        self,
        frame: "pa_agent.data.base.KlineFrame",
        cancel_token: CancelToken,
        event_queue: asyncio.Queue,
        loop: asyncio.AbstractEventLoop,
        bar_count: int,
        stance: str,
        previous_record: "pa_agent.records.schema.AnalysisRecord | None" = None,
        incremental_new_bar_count: int | None = None,
    ) -> None:
        """Run orchestrator.submit() in a thread and push events to the async queue."""

        def _put(item: dict) -> None:
            loop.call_soon_threadsafe(event_queue.put_nowait, item)

        def _on_event(ev: OrchestratorEvent) -> None:
            _put({"event": ev.name})

        def _on_s1_reasoning(text: str) -> None:
            _put({"event": "stage1_reasoning", "text": text})

        def _on_s1_content(text: str) -> None:
            _put({"event": "stage1_content", "text": text})

        def _on_s2_reasoning(text: str) -> None:
            _put({"event": "stage2_reasoning", "text": text})

        def _on_s2_content(text: str) -> None:
            _put({"event": "stage2_content", "text": text})

        try:
            record = self._orch.submit(
                frame=frame,
                cancel_token=cancel_token,
                on_event=_on_event,
                on_stage1_reasoning=_on_s1_reasoning,
                on_stage1_content=_on_s1_content,
                on_stage2_reasoning=_on_s2_reasoning,
                on_stage2_content=_on_s2_content,
                previous_record=previous_record,
                incremental_new_bar_count=incremental_new_bar_count,
            )
        except Exception as exc:
            _put({"event": "error", "type": "unexpected", "message": str(exc)})
            _put(None)
            return

        # Push final results or error details after submit returns
        if record.exception:
            exc_dict = record.exception
            if isinstance(exc_dict, dict):
                _put({"event": "error", **exc_dict})
            else:
                _put({"event": "error", "message": str(exc_dict)})
        else:
            if record.stage1_diagnosis:
                _put({"event": "stage1_result", **record.stage1_diagnosis})
            if record.stage2_decision:
                _put({"event": "stage2_decision", **record.stage2_decision})

        # Update ledger with token usage
        if self._ledger is not None:
            usage = record.usage_total
            if usage and isinstance(usage, dict) and (usage.get("prompt_tokens") or usage.get("completion_tokens")):
                try:
                    from pa_agent.ai.deepseek_client import AIUsage
                    self._ledger.add(AIUsage(
                        prompt_tokens=usage.get("prompt_tokens", 0),
                        cached_prompt_tokens=usage.get("cached_prompt_tokens", 0),
                        completion_tokens=usage.get("completion_tokens", 0),
                        total_tokens=usage.get("total_tokens", 0),
                    ))
                except Exception:
                    pass  # ledger update failure should not break the flow

        # Store successful record for incremental analysis
        if not record.exception and record.stage2_decision:
            self._previous_record = record
            # Create chat session for follow-up
            if self._client is not None:
                try:
                    from pa_agent.orchestrator.free_chat import FreeChatSession
                    self._chat_session = FreeChatSession(
                        base_record=record,
                        client=self._client,
                        assembler=self._assembler,
                        pending_writer=self._pending_writer,
                        ledger=self._ledger,
                        settings=self._settings,
                    )
                except Exception:
                    pass  # chat session creation failure should not break the flow

        self._push_debug_turns(record)

        _put({"event": "done"})
        _put(None)

    # ── Debug turns helper ────────────────────────────────────────────────────

    def _push_debug_turns(self, record: object) -> None:
        """Extract stage1/stage2 debug turns from a completed record."""
        from pa_agent.records.schema import AnalysisRecord
        from pa_agent.web.api.debug import add_turn

        if not isinstance(record, AnalysisRecord):
            return

        # Stage 1
        if record.stage1_messages:
            s1_system = next(
                (m.get("content", "") for m in record.stage1_messages if m.get("role") == "system"),
                "",
            )
            s1_user = next(
                (m.get("content", "") for m in record.stage1_messages if m.get("role") == "user"),
                "",
            )

            validation_info: dict = {"status": "ok"}
            if record.exception and record.exception.get("stage") == "stage1":
                exc_type = record.exception.get("type")
                if exc_type == "validation_error":
                    validation_info = {
                        "status": "error",
                        "category": record.exception.get("category"),
                        "message": record.exception.get("message"),
                    }
                else:
                    validation_info = {
                        "status": "error",
                        "type": exc_type,
                        "message": record.exception.get("message"),
                    }
            elif not record.stage1_diagnosis:
                validation_info = {"status": "unknown"}

            add_turn(
                {
                    "label": "阶段一 · 市场诊断",
                    "system_prompt": s1_system,
                    "user_prompt": s1_user,
                    "raw_response": record.stage1_response,
                    "validation_info": validation_info,
                }
            )

        # Stage 2
        if record.stage2_messages:
            s2_system = next(
                (m.get("content", "") for m in record.stage2_messages if m.get("role") == "system"),
                "",
            )
            s2_user = next(
                (m.get("content", "") for m in reversed(record.stage2_messages) if m.get("role") == "user"),
                "",
            )

            validation_info = {"status": "ok"}
            if record.exception and record.exception.get("stage") == "stage2":
                exc_type = record.exception.get("type")
                if exc_type == "validation_error":
                    validation_info = {
                        "status": "error",
                        "category": record.exception.get("category"),
                        "message": record.exception.get("message"),
                    }
                else:
                    validation_info = {
                        "status": "error",
                        "type": exc_type,
                        "message": record.exception.get("message"),
                    }
            elif not record.stage2_decision:
                validation_info = {"status": "unknown"}

            add_turn(
                {
                    "label": "阶段二 · 交易决策",
                    "system_prompt": s2_system,
                    "user_prompt": s2_user,
                    "raw_response": record.stage2_response,
                    "validation_info": validation_info,
                }
            )
        elif record.stage2_decision and not record.stage2_messages:
            # Gate short-circuit: no API call was made for stage 2
            add_turn(
                {
                    "label": "阶段二 · 交易决策",
                    "system_prompt": "",
                    "user_prompt": "（阶段一闸门未通过，跳过阶段二模型调用）",
                    "raw_response": None,
                    "validation_info": {"status": "skipped", "reason": "gate_shortcircuited"},
                }
            )

    async def followup(
        self,
        text: str,
        *,
        cancel_check_interval: float = 0.5,
        is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    ) -> AsyncIterator[dict]:
        """Yield SSE-compatible events from a follow-up chat turn."""
        if self._chat_session is None:
            yield {"event": "error", "message": "No active analysis record — submit an analysis first"}
            return

        event_queue: asyncio.Queue[dict | None] = asyncio.Queue()
        cancel_token = CancelToken()
        loop = asyncio.get_running_loop()

        # Start cancel watcher
        watcher_task = asyncio.create_task(
            self._cancel_watcher(cancel_token, is_disconnected, cancel_check_interval)
        )

        # Run chat in executor
        executor_task = loop.run_in_executor(
            None,
            self._run_followup_sync,
            text,
            cancel_token,
            event_queue,
            loop,
        )

        try:
            while True:
                event = await event_queue.get()
                if event is None:
                    break
                yield event
        finally:
            cancel_token.set()
            watcher_task.cancel()
            try:
                await watcher_task
            except asyncio.CancelledError:
                pass
            if not executor_task.done():
                executor_task.cancel()
            try:
                await executor_task
            except asyncio.CancelledError:
                pass

    def _run_followup_sync(
        self,
        text: str,
        cancel_token: CancelToken,
        event_queue: asyncio.Queue,
        loop: asyncio.AbstractEventLoop,
    ) -> None:
        """Run FreeChatSession.send() in a thread and push events to the async queue."""

        def _put(item: dict) -> None:
            loop.call_soon_threadsafe(event_queue.put_nowait, item)

        def _on_reasoning(chunk: str) -> None:
            _put({"event": "followup_reasoning", "text": chunk})

        def _on_content(chunk: str) -> None:
            _put({"event": "followup_content", "text": chunk})

        try:
            reply = self._chat_session.send(
                text,
                cancel_token=cancel_token,
                on_reasoning_token=_on_reasoning,
                on_content_token=_on_content,
            )
        except Exception as exc:
            _put({"event": "error", "type": "unexpected", "message": str(exc)})
            _put(None)
            return

        _put({"event": "followup_reply", "content": reply.content})
        _put({"event": "done"})
        _put(None)

    # ── Mock fallback (preserved for testing) ─────────────────────────────────

    async def _mock_submit(self, bar_count: int, stance: str) -> AsyncIterator[dict]:
        """Yield mock analysis events when no real orchestrator is wired."""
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

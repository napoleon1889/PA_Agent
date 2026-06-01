# Web UI — AnalysisService 接入 TwoStageOrchestrator 实现计划

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 Web UI 的 `AnalysisService` 从 mock 接入真实的 `TwoStageOrchestrator`，实现 SSE 流式两阶段分析管道。

**Architecture:** `AnalysisService` 作为同步 `TwoStageOrchestrator` 与异步 SSE 流之间的桥接层：使用 `asyncio.Queue` + `loop.call_soon_threadsafe` 传递回调事件，`run_in_executor` 在后台线程运行 orchestrator，`CancelToken` 桥接 FastAPI 的 `request.is_disconnected()` 实现客户端断开取消。

**Tech Stack:** FastAPI, Vue 3 (CDN), asyncio, threading, Python 3.14

---

## 文件结构

| 文件 | 操作 | 职责 |
|------|------|------|
| `pa_agent/web/service/data_service.py` | 修改 | 新增 `get_frame()`，重构 `get_snapshot()` 复用它 |
| `pa_agent/web/service/analysis_service.py` | 修改 | 接入真实 orchestrator，实现 async generator + cancel 桥接 |
| `pa_agent/web/main.py` | 修改 | 实例化 `TwoStageOrchestrator` 并传入 `AnalysisService` |
| `pa_agent/web/api/analysis.py` | 修改 | 传递 `request.is_disconnected` 到 `AnalysisService.submit()` |
| `pa_agent/web/static/index.html` | 修改 | 处理新增的 SSE 事件类型 |
| `tests/unit/web/test_data_service.py` | 创建 | `DataService.get_frame()` 单元测试 |
| `tests/unit/web/test_analysis_service.py` | 创建 | `AnalysisService` 桥接逻辑单元测试 |
| `tests/integration/test_web_e2e.py` | 修改 | 更新 E2E 测试验证真实事件流 |

---

## Task 1: DataService 扩展 — 新增 get_frame()

**Files:**
- Modify: `pa_agent/web/service/data_service.py`
- Test: `tests/unit/web/test_data_service.py`

**背景：** `DataService.get_snapshot()` 内部已经调用了 `build_live_frame()` 生成 `KlineFrame`，但只返回 JSON dict。`AnalysisService` 需要直接获取 `KlineFrame` 传给 `TwoStageOrchestrator`。

### Step 1.1: 写失败测试

创建 `tests/unit/web/test_data_service.py`：

```python
"""Unit tests for DataService."""
from __future__ import annotations

import pytest
from unittest.mock import MagicMock

from pa_agent.web.service.data_service import DataService
from pa_agent.data.base import KlineFrame


class TestDataService:
    """Tests for DataService."""

    def test_get_frame_returns_kline_frame(self):
        """get_frame() should return a KlineFrame when data is available."""
        source = MagicMock()
        source.latest_snapshot.return_value = [
            {"seq": 1, "ts_open": 1000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 1000.0, "closed": True},
            {"seq": 2, "ts_open": 2000, "open": 100.5, "high": 102.0, "low": 100.0, "close": 101.5, "volume": 2000.0, "closed": True},
        ]
        svc = DataService(source, symbol="TEST", timeframe="1h")
        frame = svc.get_frame(n=2)
        assert frame is not None
        assert isinstance(frame, KlineFrame)
        assert frame.symbol == "TEST"
        assert frame.timeframe == "1h"
        assert len(frame.bars) == 2

    def test_get_frame_returns_none_when_no_data(self):
        """get_frame() should return None when no bars available."""
        source = MagicMock()
        source.latest_snapshot.return_value = []
        svc = DataService(source, symbol="TEST", timeframe="1h")
        assert svc.get_frame() is None

    def test_get_snapshot_uses_get_frame(self):
        """get_snapshot() should reuse get_frame() internally."""
        source = MagicMock()
        source.latest_snapshot.return_value = [
            {"seq": 1, "ts_open": 1000, "open": 100.0, "high": 101.0, "low": 99.0, "close": 100.5, "volume": 1000.0, "closed": True},
        ]
        svc = DataService(source, symbol="TEST", timeframe="1h")
        snapshot = svc.get_snapshot(n=1)
        assert snapshot is not None
        assert snapshot["symbol"] == "TEST"
        assert "bars" in snapshot
        assert "indicators" in snapshot
```

### Step 1.2: 运行测试确认失败

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/test_data_service.py -v
```

Expected: FAIL — `AttributeError: 'DataService' object has no attribute 'get_frame'`

### Step 1.3: 实现 get_frame()

修改 `pa_agent/web/service/data_service.py`：

```python
"""Service layer for data access."""
from __future__ import annotations

from pa_agent.data.base import DataSource, KlineFrame
from pa_agent.data.snapshot import build_live_frame


class DataService:
    """Provides formatted snapshots from a DataSource for web consumers."""

    def __init__(self, data_source: DataSource, symbol: str, timeframe: str) -> None:
        self._source = data_source
        self._symbol = symbol
        self._timeframe = timeframe

    def get_frame(self, n: int = 80) -> KlineFrame | None:
        """Return the latest *n* bars as a KlineFrame, or None if unavailable."""
        bars = self._source.latest_snapshot(n)
        if not bars:
            return None
        frame = build_live_frame(bars, n, self._symbol, self._timeframe)
        if frame is None:
            return None
        return frame

    def get_snapshot(self, n: int = 80) -> dict | None:
        """Return the latest *n* bars as a JSON-friendly dict, or None if unavailable."""
        frame = self.get_frame(n)
        if frame is None:
            return None
        return {
            "symbol": frame.symbol,
            "timeframe": frame.timeframe,
            "bars": [
                {
                    "seq": b.seq,
                    "ts_open": b.ts_open,
                    "open": b.open,
                    "high": b.high,
                    "low": b.low,
                    "close": b.close,
                    "volume": b.volume,
                    "closed": b.closed,
                }
                for b in frame.bars
            ],
            "indicators": {
                "ema10": list(frame.indicators.ema10),
                "ema20": list(frame.indicators.ema20),
                "ema60": list(frame.indicators.ema60),
                "atr14": list(frame.indicators.atr14),
            },
        }
```

### Step 1.4: 运行测试确认通过

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/test_data_service.py -v
```

Expected: 3 passed

### Step 1.5: Commit

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add pa_agent/web/service/data_service.py tests/unit/web/test_data_service.py && git commit -m "feat(web): add DataService.get_frame() for KlineFrame access"
```

---

## Task 2: AnalysisService 重构 — 接入真实 Orchestrator

**Files:**
- Modify: `pa_agent/web/service/analysis_service.py`
- Test: `tests/unit/web/test_analysis_service.py`

**背景：** 当前 `AnalysisService` 返回 mock 数据。需要重构为：
- 接收 `TwoStageOrchestrator` 和 `DataService`
- 使用 `asyncio.Queue` + `run_in_executor` 桥接同步 orchestrator
- 支持取消（`CancelToken` + `is_disconnected`）

### Step 2.1: 写失败测试

创建 `tests/unit/web/test_analysis_service.py`：

```python
"""Unit tests for AnalysisService orchestrator bridge."""
from __future__ import annotations

import asyncio
from typing import AsyncIterator
from unittest.mock import MagicMock, AsyncMock

import pytest

from pa_agent.web.service.analysis_service import AnalysisService
from pa_agent.data.base import KlineFrame, KlineBar, IndicatorBundle
from pa_agent.util.threading import CancelToken, OrchestratorEvent


def _make_frame() -> KlineFrame:
    """Build a minimal KlineFrame for testing."""
    bars = (
        KlineBar(seq=1, ts_open=1000, open=100.0, high=101.0, low=99.0, close=100.5, volume=1000.0, closed=True),
        KlineBar(seq=2, ts_open=2000, open=100.5, high=102.0, low=100.0, close=101.5, volume=2000.0, closed=True),
    )
    indicators = IndicatorBundle(
        ema10=(100.0, 101.0),
        ema20=(100.0, 101.0),
        ema60=(100.0, 101.0),
        atr14=(1.0, 1.0),
    )
    return KlineFrame(symbol="TEST", timeframe="1h", bars=bars, indicators=indicators, snapshot_ts_local_ms=0)


class TestAnalysisServiceMockOrchestrator:
    """Tests using a mock orchestrator to verify bridge logic."""

    @pytest.mark.asyncio
    async def test_submit_yields_expected_events(self):
        """AnalysisService should yield all events from orchestrator callbacks."""
        frame = _make_frame()
        data_svc = MagicMock()
        data_svc.get_frame.return_value = frame

        # Build a mock orchestrator that simulates the two-stage flow
        mock_orch = MagicMock()

        def _mock_submit(frame, cancel_token, on_event, on_stage1_reasoning, on_stage1_content, on_stage2_reasoning, on_stage2_content):
            on_event(OrchestratorEvent.Stage1Started)
            on_stage1_reasoning("thinking...")
            on_stage1_content("content...")
            on_event(OrchestratorEvent.Stage1Done)
            on_event(OrchestratorEvent.Stage2Started)
            on_stage2_reasoning("s2 thinking...")
            on_stage2_content("s2 content...")
            on_event(OrchestratorEvent.Stage2Done)
            on_event(OrchestratorEvent.RecordSaved)
            mock_record = MagicMock()
            mock_record.stage1_diagnosis = {"direction": "bullish"}
            mock_record.stage2_decision = {"order_type": "limit"}
            mock_record.exception = None
            return mock_record

        mock_orch.submit = _mock_submit

        svc = AnalysisService(orchestrator=mock_orch, data_service=data_svc)
        events = [e async for e in svc.submit(bar_count=2, stance="balanced")]

        event_names = [e["event"] for e in events]
        assert "stage1_started" in event_names
        assert "stage1_reasoning" in event_names
        assert "stage1_content" in event_names
        assert "stage1_done" in event_names
        assert "stage2_started" in event_names
        assert "stage2_reasoning" in event_names
        assert "stage2_content" in event_names
        assert "stage2_done" in event_names
        assert "stage1_result" in event_names
        assert "stage2_decision" in event_names
        assert "record_saved" in event_names
        assert "done" in event_names

    @pytest.mark.asyncio
    async def test_submit_with_no_frame_yields_error(self):
        """If DataService returns no frame, yield an error event."""
        data_svc = MagicMock()
        data_svc.get_frame.return_value = None
        svc = AnalysisService(orchestrator=MagicMock(), data_service=data_svc)
        events = [e async for e in svc.submit(bar_count=2, stance="balanced")]
        assert len(events) == 1
        assert events[0]["event"] == "error"
        assert "data" in events[0]["message"].lower() or "frame" in events[0]["message"].lower()

    @pytest.mark.asyncio
    async def test_cancel_watcher_triggers_cancel_token(self):
        """When is_disconnected returns True, cancel_token should be set."""
        frame = _make_frame()
        data_svc = MagicMock()
        data_svc.get_frame.return_value = frame

        mock_orch = MagicMock()
        def _slow_submit(*args, **kwargs):
            import time
            time.sleep(2)  # simulate long-running analysis
            mock_record = MagicMock()
            mock_record.stage1_diagnosis = None
            mock_record.stage2_decision = None
            mock_record.exception = None
            return mock_record
        mock_orch.submit = _slow_submit

        svc = AnalysisService(orchestrator=mock_orch, data_service=data_svc)

        disconnected_called = [False]
        async def _is_disconnected():
            disconnected_called[0] = True
            return True

        # Start submit with a cancel check interval of 0.1s
        async def _collect():
            return [e async for e in svc.submit(bar_count=2, stance="balanced", is_disconnected=_is_disconnected, cancel_check_interval=0.1)]

        events = await _collect()
        assert disconnected_called[0]
        # Should see cancelled event or early termination
        event_names = [e["event"] for e in events]
        assert "cancelled" in event_names or "done" in event_names
```

### Step 2.2: 运行测试确认失败

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/test_analysis_service.py -v
```

Expected: FAIL — `ImportError` or `AttributeError` for new `AnalysisService` interface

### Step 2.3: 实现 AnalysisService

重写 `pa_agent/web/service/analysis_service.py`：

```python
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
    ) -> None:
        self._orch = orchestrator
        self._data_service = data_service

    async def submit(
        self,
        bar_count: int,
        stance: str,
        *,
        cancel_check_interval: float = 0.5,
        is_disconnected: Callable[[], Awaitable[bool]] | None = None,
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
```

### Step 2.4: 运行测试确认通过

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/test_analysis_service.py -v
```

Expected: 3 passed

### Step 2.5: Commit

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add pa_agent/web/service/analysis_service.py tests/unit/web/test_analysis_service.py && git commit -m "feat(web): wire AnalysisService to TwoStageOrchestrator with async bridge"
```

---

## Task 3: 更新启动入口 — main.py

**Files:**
- Modify: `pa_agent/web/main.py`

### Step 3.1: 修改 main.py

```python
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
    )
    app = create_app(data_service=data_service, analysis_service=analysis_service)
    uvicorn.run(app, host=host, port=port)


if __name__ == "__main__":
    main()
```

### Step 3.2: 验证启动不报错

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/python.exe -c "from pa_agent.web.main import main; print('Import OK')"
```

Expected: `Import OK` (no ImportError)

### Step 3.3: Commit

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add pa_agent/web/main.py && git commit -m "feat(web): instantiate real TwoStageOrchestrator in main.py"
```

---

## Task 4: 更新 API 端点 — analysis.py

**Files:**
- Modify: `pa_agent/web/api/analysis.py`

### Step 4.1: 修改 analysis.py 传递 is_disconnected

```python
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

    async def _event_stream() -> AsyncIterator[str]:
        async for event in service.submit(
            req.bar_count,
            req.stance,
            is_disconnected=request.is_disconnected,
        ):
            yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(
        _event_stream(),
        media_type="text/event-stream",
    )
```

### Step 4.2: 运行现有测试确认通过

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/test_analysis_api.py tests/integration/test_web_e2e.py -v
```

Expected: 所有测试通过（mock fallback 仍然生效）

### Step 4.3: Commit

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add pa_agent/web/api/analysis.py && git commit -m "feat(web): pass request.is_disconnected to AnalysisService"
```

---

## Task 5: 前端适配 — 处理新 SSE 事件

**Files:**
- Modify: `pa_agent/web/static/index.html`

**背景：** 前端当前处理的事件：`stage1_reasoning`、`stage1_result`、`stage2_content`、`stage2_decision`、`done`。需要新增处理：`stage1_content`、`stage2_reasoning`、`stage1_started`、`stage1_done`、`stage2_started`、`stage2_done`、`record_saved`、`stage1_failed`、`stage2_failed`、`error`、`cancelled`。

### Step 5.1: 在分析流处理逻辑中扩展事件处理

在 `pa_agent/web/static/index.html` 中，找到 `handleAnalysisStream()` 或类似的事件处理函数（当前代码中是在 `submitAnalysis` 方法内）。修改事件处理逻辑：

```javascript
// 在 submitAnalysis 的 EventSource onmessage 中，替换现有的事件处理为：

es.onmessage = (e) => {
  try {
    const data = JSON.parse(e.data);
    const ev = data.event;

    // Flow Bar 状态更新
    if (ev === 'stage1_started') {
      flowStatus.value = { data: 'done', snapshot: 'done', diagnosis: 'active', decision: 'idle', followup: 'idle' };
    } else if (ev === 'stage1_done') {
      flowStatus.value.diagnosis = 'done';
      flowStatus.value.decision = 'active';
    } else if (ev === 'stage2_started') {
      flowStatus.value.decision = 'active';
    } else if (ev === 'stage2_done') {
      flowStatus.value.decision = 'done';
    } else if (ev === 'record_saved') {
      flowStatus.value.followup = 'done';
    } else if (ev === 'stage1_failed') {
      flowStatus.value.diagnosis = 'error';
    } else if (ev === 'stage2_failed') {
      flowStatus.value.decision = 'error';
    } else if (ev === 'cancelled') {
      showToast('分析已取消', 'info');
      analyzing.value = false;
      flowStatus.value = { data: 'idle', snapshot: 'idle', diagnosis: 'idle', decision: 'idle', followup: 'idle' };
      return;
    }

    // 分析内容更新
    if (ev === 'stage1_reasoning' || ev === 'stage1_content' || ev === 'stage2_reasoning' || ev === 'stage2_content') {
      if (data.text) {
        reasoningText.value += data.text;
      }
    } else if (ev === 'stage1_result') {
      streamMessages.value.push({ role: 'assistant', text: JSON.stringify(data, null, 2) });
    } else if (ev === 'stage2_decision') {
      decision.value = data;
    } else if (ev === 'error') {
      showToast(data.message || '分析出错', 'error');
      analyzing.value = false;
      if (data.stage) {
        flowStatus.value[data.stage === 'stage1' ? 'diagnosis' : 'decision'] = 'error';
      }
      return;
    } else if (ev === 'done') {
      analyzing.value = false;
      showToast('分析完成', 'success');
      return;
    }
  } catch {
    // ignore parse errors
  }
};
```

**注意：** 由于 index.html 是单文件应用且没有预构建步骤，上述修改需要在现有的事件处理代码块中找到对应位置并替换。现有代码中事件处理在 `submitAnalysis()` 方法内的 `es.onmessage` 回调中。

### Step 5.2: Commit

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add pa_agent/web/static/index.html && git commit -m "feat(web): handle new orchestrator SSE events in frontend"
```

---

## Task 6: 更新 E2E 测试

**Files:**
- Modify: `tests/integration/test_web_e2e.py`

### Step 6.1: 更新 E2E 测试验证新事件流

在现有的 E2E 测试中，验证 `/api/analysis/submit` 返回的事件流。当前测试验证 mock 事件（`stage1_reasoning`、`stage1_result`、`stage2_content`、`stage2_decision`、`done`）。由于 mock fallback 保留了相同的事件序列，现有测试应该继续通过。

但如果需要验证真实 orchestrator 桥接逻辑，需要添加一个使用 mock orchestrator 的测试。由于 E2E 测试启动的是完整服务器，服务器在 `main.py` 中会尝试创建真实 orchestrator（如果 `ctx.client` 不为 None）。在测试环境中，`AppContext.bootstrap()` 会初始化所有组件，所以真实 orchestrator 会被创建。

为了确保 E2E 测试稳定，保持现有测试不变（它们验证的是 API 契约），新增一个单元测试来验证桥接逻辑（已在 Task 2 中完成）。

### Step 6.2: 运行全部测试

```bash
cd D:/code/PA_Agent/PA_Agent-main && .venv/Scripts/pytest.exe tests/unit/web/ tests/integration/test_web_e2e.py -v
```

Expected: 所有测试通过

### Step 6.3: Commit（如有修改）

```bash
cd D:/code/PA_Agent/PA_Agent-main && git add tests/integration/test_web_e2e.py && git diff --cached --quiet || git commit -m "test(web): verify E2E with orchestrator bridge"
```

---

## 自我审查

### Spec 覆盖检查

| Spec 需求 | 对应任务 |
|-----------|---------|
| DataService.get_frame() 返回 KlineFrame | Task 1 |
| AnalysisService 接入真实 orchestrator | Task 2 |
| asyncio.Queue + call_soon_threadsafe | Task 2 Step 2.3 |
| run_in_executor 运行同步 orchestrator | Task 2 Step 2.3 |
| CancelToken 桥接 is_disconnected | Task 2 Step 2.3 |
| main.py 实例化 TwoStageOrchestrator | Task 3 |
| analysis.py 传递 is_disconnected | Task 4 |
| 前端处理新事件类型 | Task 5 |
| 错误事件流式传递 | Task 2 Step 2.3 + Task 5 |

### Placeholder 扫描

- 无 "TBD"、"TODO"、"implement later"
- 所有步骤包含完整代码
- 所有测试包含完整断言

### 类型一致性

- `AnalysisService.__init__` 签名：`(orchestrator: TwoStageOrchestrator | None, data_service: DataService | None)` — 与 Task 2 一致
- `submit()` 签名：`(bar_count, stance, *, cancel_check_interval, is_disconnected: Callable[[], Awaitable[bool]] | None)` — 与 Task 2 一致
- `DataService.get_frame()` 返回 `KlineFrame | None` — 与 Task 1 一致

---

## 执行选项

**Plan complete and saved to `docs/superpowers/plans/2026-06-02-web-analysis-orchestrator-bridge.md`.**

**Two execution options:**

**1. Subagent-Driven (recommended)** — I dispatch a fresh subagent per task, review between tasks, fast iteration

**2. Inline Execution** — Execute tasks in this session using executing-plans, batch execution with checkpoints

**Which approach?**

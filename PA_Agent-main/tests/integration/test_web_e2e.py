"""End-to-end test: start web server, exercise all HTTP endpoints."""
from __future__ import annotations

import json
from collections.abc import AsyncIterator
from typing import Any
from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from pa_agent.data.base import IndicatorBundle, KlineBar, KlineFrame
from pa_agent.web.server import create_app
from pa_agent.web.service.data_service import DataService
from pa_agent.web.service.analysis_service import AnalysisService


def _make_frame() -> KlineFrame:
    """Return a minimal KlineFrame for mocking."""
    bars = (
        KlineBar(
            seq=1,
            ts_open=1_700_000_000_000,
            open=100.0,
            high=105.0,
            low=99.0,
            close=102.0,
            volume=1000.0,
            closed=True,
        ),
    )
    return KlineFrame(
        symbol="TEST",
        timeframe="1m",
        bars=bars,
        indicators=IndicatorBundle(
            ema10=(100.0,),
            ema20=(100.0,),
            ema60=(100.0,),
            atr14=(5.0,),
        ),
        snapshot_ts_local_ms=1_700_000_000_000,
    )


async def _finite_kline_stream(data_service: DataService) -> AsyncIterator[str]:
    """Finite SSE generator used to test /api/stream without hanging.

    The production _event_stream contains an infinite ``while True`` loop.
    TestClient cannot reliably cancel it, so we substitute a finite
    generator that yields one event and then exits cleanly.
    """
    snapshot = data_service.get_snapshot()
    if snapshot:
        yield f"event: kline_frame\ndata: {json.dumps(snapshot)}\n\n"


class TestWebE2E:
    """End-to-end tests for the web UI module."""

    @patch("pa_agent.web.service.data_service.build_live_frame")
    def test_full_flow(self, mock_build: MagicMock) -> None:
        """Exercise every web endpoint in a single flow."""
        frame = _make_frame()
        mock_build.return_value = frame
        mock_source = MagicMock()
        mock_source.latest_snapshot.return_value = frame.bars

        data_svc = DataService(mock_source, symbol="TEST", timeframe="1m")
        analysis_svc = AnalysisService(orchestrator=None)
        app = create_app(data_service=data_svc, analysis_service=analysis_svc)
        client = TestClient(app)

        # 1. Root
        r = client.get("/")
        assert r.status_code == 200
        assert "text/html" in r.headers["content-type"]
        assert "<!DOCTYPE html>" in r.text

        # 2. Static CSS
        r = client.get("/static/css/app.css")
        assert r.status_code == 200
        assert "text/css" in r.headers["content-type"]

        # 3. Data snapshot
        r = client.get("/api/data/snapshot")
        assert r.status_code == 200
        data = r.json()
        assert data["symbol"] == "TEST"
        assert len(data["bars"]) == 1
        assert data["bars"][0]["close"] == 102.0
        assert "indicators" in data

        # 4. SSE stream — use a finite generator so TestClient can consume
        #    the response without hanging on the production infinite loop.
        with patch("pa_agent.web.api.stream._event_stream", _finite_kline_stream):
            r = client.get("/api/stream")
            assert r.status_code == 200
            assert "text/event-stream" in r.headers["content-type"]
            assert "event: kline_frame" in r.text

        # 5. Settings GET
        r = client.get("/api/settings")
        assert r.status_code == 200
        assert "general" in r.json()
        assert "provider" in r.json()

        # 6. Settings POST — verify persistence with a distinct value, then restore
        original = client.get("/api/settings").json()["general"]["analysis_bar_count"]
        test_value = 42 if original != 42 else 43
        try:
            r = client.post(
                "/api/settings", json={"general": {"analysis_bar_count": test_value}}
            )
            assert r.status_code == 200
            assert r.json()["status"] == "ok"
            r = client.get("/api/settings")
            assert r.json()["general"]["analysis_bar_count"] == test_value
        finally:
            client.post(
                "/api/settings", json={"general": {"analysis_bar_count": original}}
            )

        # 7. Analysis submit — AnalysisService.submit is finite (yields 5 events)
        #    so the endpoint completes naturally without any patches.
        r = client.post("/api/analysis/submit", json={"bar_count": 80, "stance": "balanced"})
        assert r.status_code == 200
        assert "text/event-stream" in r.headers["content-type"]
        assert "event: stage1_reasoning" in r.text

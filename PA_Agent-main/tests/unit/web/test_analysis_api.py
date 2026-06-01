"""Tests for analysis API."""
from __future__ import annotations

from fastapi.testclient import TestClient

from pa_agent.web.server import create_app
from pa_agent.web.service.analysis_service import AnalysisService


class TestAnalysisApi:
    def test_submit_returns_sse_events(self) -> None:
        """POST /api/analysis/submit returns an SSE stream with analysis events."""
        svc = AnalysisService(orchestrator=None)
        app = create_app(analysis_service=svc)
        client = TestClient(app)

        response = client.post(
            "/api/analysis/submit", json={"bar_count": 80, "stance": "balanced"}
        )
        assert response.status_code == 200
        assert "text/event-stream" in response.headers["content-type"]
        content = next(response.iter_text())
        assert "event: stage1_reasoning" in content

    def test_submit_503_when_uninitialized(self) -> None:
        """POST /api/analysis/submit returns 503 when the analysis service is not set."""
        app = create_app(analysis_service=None)
        client = TestClient(app)

        response = client.post(
            "/api/analysis/submit", json={"bar_count": 80, "stance": "balanced"}
        )
        assert response.status_code == 503

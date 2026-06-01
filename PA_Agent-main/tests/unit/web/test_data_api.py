"""Tests for data API."""
from __future__ import annotations

from unittest.mock import MagicMock, patch

from fastapi.testclient import TestClient

from pa_agent.data.base import IndicatorBundle, KlineBar, KlineFrame
from pa_agent.web.server import create_app
from pa_agent.web.service.data_service import DataService


def _mock_frame() -> KlineFrame:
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


class TestDataApi:
    @patch("pa_agent.web.service.data_service.build_live_frame")
    def test_snapshot_returns_frame(self, mock_build: MagicMock) -> None:
        """GET /api/data/snapshot returns the current K-line frame."""
        frame = _mock_frame()
        mock_build.return_value = frame
        mock_source = MagicMock()
        mock_source.latest_snapshot.return_value = frame.bars

        svc = DataService(mock_source, symbol="TEST", timeframe="1m")
        app = create_app(data_service=svc)
        client = TestClient(app)

        response = client.get("/api/data/snapshot")
        assert response.status_code == 200
        data = response.json()
        assert data["symbol"] == "TEST"
        assert len(data["bars"]) == 1
        assert data["bars"][0]["close"] == 102.0

    def test_snapshot_503_when_no_data(self) -> None:
        """GET /api/data/snapshot returns 503 when the data source has no bars."""
        mock_source = MagicMock()
        mock_source.latest_snapshot.return_value = []
        svc = DataService(mock_source, symbol="TEST", timeframe="1m")
        app = create_app(data_service=svc)
        client = TestClient(app)

        response = client.get("/api/data/snapshot")
        assert response.status_code == 503

    def test_snapshot_503_when_service_uninitialized(self) -> None:
        """GET /api/data/snapshot returns 503 when the data service is not set."""
        app = create_app(data_service=None)
        client = TestClient(app)

        response = client.get("/api/data/snapshot")
        assert response.status_code == 503

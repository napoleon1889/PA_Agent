"""Unit tests for DataService."""
from __future__ import annotations

from unittest.mock import MagicMock

from pa_agent.web.service.data_service import DataService
from pa_agent.data.base import KlineFrame, KlineBar


class TestDataService:
    """Tests for DataService."""

    def test_get_frame_returns_kline_frame(self):
        """get_frame() should return a KlineFrame when data is available."""
        source = MagicMock()
        source.latest_snapshot.return_value = [
            KlineBar(seq=1, ts_open=1000, open=100.0, high=101.0, low=99.0, close=100.5, volume=1000.0, closed=True),
            KlineBar(seq=2, ts_open=2000, open=100.5, high=102.0, low=100.0, close=101.5, volume=2000.0, closed=True),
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
            KlineBar(seq=1, ts_open=1000, open=100.0, high=101.0, low=99.0, close=100.5, volume=1000.0, closed=True),
        ]
        svc = DataService(source, symbol="TEST", timeframe="1h")
        snapshot = svc.get_snapshot(n=1)
        assert snapshot is not None
        assert snapshot["symbol"] == "TEST"
        assert "bars" in snapshot
        assert "indicators" in snapshot

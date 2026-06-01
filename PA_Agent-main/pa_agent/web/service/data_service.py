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

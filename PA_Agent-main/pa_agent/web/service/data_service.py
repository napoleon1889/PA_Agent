"""Service layer for data access."""
from __future__ import annotations

from typing import Any

from pa_agent.data.base import DataSource, DataSourceTransientError, KlineFrame
from pa_agent.data.snapshot import build_live_frame


class DataService:
    """Provides formatted snapshots from a DataSource for web consumers."""

    def __init__(
        self,
        data_source: DataSource,
        symbol: str,
        timeframe: str,
        settings: Any = None,
    ) -> None:
        self._source = data_source
        self._symbol = symbol
        self._timeframe = timeframe
        self._settings = settings
        self.last_error: str | None = None

    def _ensure_subscription(self) -> None:
        """Re-subscribe if settings symbol/timeframe changed since last call."""
        if self._settings is None:
            return
        g = getattr(self._settings, "general", None)
        if g is None:
            return
        new_symbol = getattr(g, "last_symbol", None) or self._symbol
        new_timeframe = getattr(g, "last_timeframe", None) or self._timeframe
        if new_symbol != self._symbol or new_timeframe != self._timeframe:
            self._source.subscribe(new_symbol, new_timeframe)
            self._symbol = new_symbol
            self._timeframe = new_timeframe

    def update_subscription(self, symbol: str, timeframe: str) -> None:
        """Re-subscribe the data source to a new symbol/timeframe."""
        if symbol != self._symbol or timeframe != self._timeframe:
            self._source.subscribe(symbol, timeframe)
            self._symbol = symbol
            self._timeframe = timeframe

    def get_frame(self, n: int = 80) -> KlineFrame | None:
        """Return the latest *n* bars as a KlineFrame, or None if unavailable."""
        self._ensure_subscription()
        # build_live_frame needs n+1 bars when the newest bar is still forming,
        # so fetch one extra to ensure we can build the frame.
        self.last_error = None
        try:
            bars = self._source.latest_snapshot(n + 1)
        except DataSourceTransientError as exc:
            self.last_error = str(exc)
            return None
        except Exception as exc:
            self.last_error = str(exc)
            return None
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

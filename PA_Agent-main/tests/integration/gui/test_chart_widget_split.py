"""Integration tests for ChartWidget split-pane (price + volume)."""
from __future__ import annotations

import numpy as np
import pytest

from pa_agent.data.base import KlineBar, KlineFrame, IndicatorBundle
from pa_agent.gui.chart_widget import ChartWidget


def _make_frame(n: int = 5) -> KlineFrame:
    bars = []
    for i in range(n, 0, -1):
        bars.append(
            KlineBar(
                seq=i,
                ts_open=1_000_000 + i * 60_000,
                open=100.0 + i,
                high=102.0 + i,
                low=99.0 + i,
                close=101.0 + i,
                volume=float(i * 100),
                closed=True,
            )
        )
    return KlineFrame(
        symbol="TEST",
        timeframe="1m",
        bars=tuple(bars),
        indicators=IndicatorBundle(
            ema10=[np.nan] * n,
            ema20=[np.nan] * n,
            ema60=[np.nan] * n,
            atr14=[np.nan] * n,
        ),
        snapshot_ts_local_ms=1_000_000,
    )


class TestChartWidgetSplitPane:
    def test_two_plot_items_exist(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        assert cw._price_plot is not None
        assert cw._volume_plot is not None

    def test_x_link_established(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        # setXLink stores the linked view in _xLink
        assert cw._volume_plot.vb.linkedView(0) == cw._price_plot.vb

    def test_render_frame_does_not_raise(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        frame = _make_frame(5)
        cw.set_frame_now(frame, fit_view=False)
        # If no exception was raised, rendering succeeded
        assert cw.displayed_frame() is not None

    def test_fit_view_with_data(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        frame = _make_frame(5)
        cw.set_frame_now(frame, fit_view=True)
        assert cw.fit_view() is True

    def test_fit_view_without_data(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        assert cw.fit_view() is False

    def test_reset_clears_both_plots(self, qtbot):
        cw = ChartWidget()
        qtbot.addWidget(cw)
        frame = _make_frame(5)
        cw.set_frame_now(frame, fit_view=True)
        cw.reset()
        assert cw._latest_frame is None
        assert len(cw._candle_items) == 0
        assert len(cw._vol_items) == 0

# 图表分区显示 Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** 将 ChartWidget 从单 PlotWidget 重构为 GraphicsLayoutWidget + 双 PlotItem（价格区 + 成交量区），实现 K 线与成交量的分区显示。

**Architecture:** 用 pyqtgraph 原生的 `GraphicsLayoutWidget` 托管两个 `PlotItem`，上方价格区显示 K 线/EMA/决策线，下方成交量区显示成交量柱。X 轴通过 `setXLink` 联动。

**Tech Stack:** PyQt6, pyqtgraph 0.14.0

---

## File Structure

| File | Action | Responsibility |
|------|--------|----------------|
| `pa_agent/gui/chart_widget.py` | Heavy modify | 重构为 GraphicsLayoutWidget，拆分渲染到两个 PlotItem |
| `pa_agent/gui/widgets/overlay_lines.py` | Light modify | 泛化 `set_lines`/`clear_lines` 参数类型，接受 PlotItem |
| `tests/integration/gui/test_chart_widget_split.py` | Create | 集成测试：验证两个 PlotItem 存在、X 轴联动、渲染不抛异常 |

---

## Task 1: 重构 ChartWidget 类继承与初始化

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:42-112`
- Test: `tests/integration/gui/test_chart_widget_split.py`

- [ ] **Step 1: 修改类继承与初始化**

将 `class ChartWidget(pg.PlotWidget)` 改为 `pg.GraphicsLayoutWidget`，并创建两个 `PlotItem`：

```python
class ChartWidget(pg.GraphicsLayoutWidget):
    def __init__(self, parent=None) -> None:
        super().__init__(parent=parent)

        # Appearance
        self.setBackground("#0d1117")

        # Price plot (top)
        self._price_plot = pg.PlotItem()
        self._price_plot.setMenuEnabled(False)
        self._price_plot.showGrid(x=False, y=True, alpha=0.3)
        self._price_plot.setLabel("left", "Price")
        self._price_plot.getAxis("bottom").setStyle(showValues=False)
        self._price_plot.getAxis("bottom").setPen("#30363d")
        self._price_plot.getViewBox().enableAutoRange(x=False, y=False)

        # Volume plot (bottom)
        self._volume_plot = pg.PlotItem()
        self._volume_plot.setMenuEnabled(False)
        self._volume_plot.showGrid(x=False, y=False)
        self._volume_plot.setLabel("left", "Vol")
        self._volume_plot.getViewBox().enableAutoRange(x=False, y=True)

        # Layout: row 0 = price, row 1 = volume
        self.ci.addItem(self._price_plot, row=0, col=0)
        self.ci.addItem(self._volume_plot, row=1, col=0)
        self.ci.setRowStretchFactor(0, 7)
        self.ci.setRowStretchFactor(1, 3)

        # X-axis linkage
        self._volume_plot.setXLink(self._price_plot)
```

其余内部状态字段保持不变（`_latest_frame`, `_dirty`, `_candle_items`, `_seq_labels`, `_ema_line`, `_ema10_line`, `_ema60_line`, `_overlay`, `_pending_decision`, `_direction_items`, `_seq_label_font_pt`, `_fit_on_next_render`, `_first_frame_fitted`, `_axis_resizing`, `_axis_drag_origin_x`, `_axis_drag_origin_w`）。

- [ ] **Step 2: 移动 crosshair / tooltip 归属到 price_plot**

十字线和 tooltip 属于价格区交互：

```python
# Crosshair + Tooltip (price plot only)
crosshair_pen = pg.mkPen(color=(56, 189, 248), width=1, style=Qt.PenStyle.DotLine)
self._v_crosshair = pg.InfiniteLine(angle=90, movable=False, pen=crosshair_pen)
self._h_crosshair = pg.InfiniteLine(angle=0, movable=False, pen=crosshair_pen)
self._v_crosshair.hide()
self._h_crosshair.hide()
self._price_plot.addItem(self._v_crosshair)
self._price_plot.addItem(self._h_crosshair)

self._tooltip = pg.TextItem(text="", color=(230, 237, 243), anchor=(0, 1))
self._tooltip.hide()
self._price_plot.addItem(self._tooltip)

# Volume bars list (now rendered into volume_plot)
self._vol_items: list[pg.BarGraphItem] = []
```

- [ ] **Step 3: 鼠标跟踪连接（仍挂到 scene）**

```python
self.scene().sigMouseMoved.connect(self._on_mouse_moved)
```

- [ ] **Step 4: 30 Hz timer 不变**

```python
self._timer = QTimer(self)
self._timer.setInterval(_TIMER_INTERVAL_MS)
self._timer.timeout.connect(self._on_timer)
self._timer.start()
```

- [ ] **Step 5: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): switch ChartWidget to GraphicsLayoutWidget with price+volume plots"
```

---

## Task 2: 泛化 OverlayLines 参数类型

**Files:**
- Modify: `pa_agent/gui/widgets/overlay_lines.py:40-81`

- [ ] **Step 1: 修改类型签名**

`OverlayLines` 当前接受 `pg.PlotWidget`，但重构后需要传入 `pg.PlotItem`。两者都有 `addItem`/`removeItem`，运行时兼容，改类型签名即可：

```python
from typing import TYPE_CHECKING

if TYPE_CHECKING:
    from pyqtgraph import PlotItem

def set_lines(self, plot: "PlotItem", entry: float, tp: float, sl: float) -> None:
    self.clear_lines(plot)
    ...
    plot.addItem(line)
    plot.addItem(label)
    ...

def clear_lines(self, plot: "PlotItem") -> None:
    for item in self._items:
        plot.removeItem(item)
    self._items.clear()
```

- [ ] **Step 2: Commit**

```bash
git add pa_agent/gui/widgets/overlay_lines.py
git commit -m "refactor(overlay): accept PlotItem instead of PlotWidget"
```

---

## Task 3: 拆分渲染逻辑到两个 PlotItem

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:373-490`

- [ ] **Step 1: 修改 `_render_frame`**

将 `self.addItem(...)` 按目标 plot 拆分：

```python
def _render_frame(self, frame: "KlineFrame") -> None:
    self._clear_candles_and_labels()
    self._clear_ema_lines()
    self._clear_vol_items()
    bars = frame.bars
    n = len(bars)
    if n == 0:
        return

    ema10_x: list[float] = []
    ema10_y: list[float] = []
    ema20_x: list[float] = []
    ema20_y: list[float] = []
    ema60_x: list[float] = []
    ema60_y: list[float] = []

    max_vol = max(b.volume for b in bars) if bars else 1.0

    for i, bar in enumerate(bars):
        x_pos = n - 1 - i
        forming = not bar.closed

        # Candle → price_plot
        candle = CandleItem(bar, x_pos, forming=forming)
        self._price_plot.addItem(candle)
        self._candle_items.append(candle)

        # Sequence label → price_plot
        if bar.seq > 0 and bar.seq % 2 == 1:
            label_y = bar.high
            seq_label = SeqLabelItem(
                bar.seq, x_pos, label_y,
                font_pt=self._seq_label_font_pt, forming=forming,
            )
            self._price_plot.addItem(seq_label)
            self._seq_labels.append(seq_label)

        # EMA points
        ema10_val = frame.indicators.ema10[i]
        if not math.isnan(ema10_val):
            ema10_x.append(float(x_pos))
            ema10_y.append(ema10_val)

        ema20_val = frame.indicators.ema20[i]
        if not math.isnan(ema20_val):
            ema20_x.append(float(x_pos))
            ema20_y.append(ema20_val)

        ema60_val = frame.indicators.ema60[i]
        if not math.isnan(ema60_val):
            ema60_x.append(float(x_pos))
            ema60_y.append(ema60_val)

        # Volume bar → volume_plot (raw volume, no price-axis conversion)
        vol_height = bar.volume  # raw volume value
        vol_color = (
            (34, 197, 94, 90) if bar.close >= bar.open else (239, 68, 68, 90)
        )
        vol_item = pg.BarGraphItem(
            x=[float(x_pos)],
            y=[0],
            height=[vol_height],
            width=0.6,
            brush=pg.mkBrush(color=vol_color),
            pen=pg.mkPen(color=vol_color[:3] + (120,), width=1),
        )
        self._volume_plot.addItem(vol_item)
        self._vol_items.append(vol_item)

    newest_forming = len(bars) > 0 and not bars[0].closed

    # EMA lines → price_plot
    if ema10_x:
        color = _EMA10_COLOR if not newest_forming else (*_EMA10_COLOR, 140)
        self._ema10_line = pg.PlotDataItem(
            x=np.array(ema10_x), y=np.array(ema10_y),
            pen=pg.mkPen(color=color, width=1),
        )
        self._price_plot.addItem(self._ema10_line)

    if ema20_x:
        color = _EMA_COLOR if not newest_forming else (*_EMA_COLOR, 140)
        self._ema_line = pg.PlotDataItem(
            x=np.array(ema20_x), y=np.array(ema20_y),
            pen=pg.mkPen(color=color, width=1),
        )
        self._price_plot.addItem(self._ema_line)

    if ema60_x:
        color = _EMA60_COLOR if not newest_forming else (*_EMA60_COLOR, 140)
        self._ema60_line = pg.PlotDataItem(
            x=np.array(ema60_x), y=np.array(ema60_y),
            pen=pg.mkPen(color=color, width=1),
        )
        self._price_plot.addItem(self._ema60_line)

    self._update_direction_marker()

    if self._fit_on_next_render:
        self._fit_on_next_render = False
        self.fit_view()
```

- [ ] **Step 2: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): split rendering into price_plot and volume_plot"
```

---

## Task 4: 调整清除方法

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:293-305`, `605-631`

- [ ] **Step 1: 修改 `reset()`**

```python
def reset(self) -> None:
    self.clear_decision_overlay()
    self._clear_candles_and_labels()
    self._clear_ema_lines()
    self._clear_vol_items()
    self._latest_frame = None
    self._dirty = False
    self._fit_on_next_render = False
    self._first_frame_fitted = False
    self._v_crosshair.hide()
    self._h_crosshair.hide()
    self._tooltip.hide()
```

- [ ] **Step 2: 修改三个 `_clear_*` 方法**

```python
def _clear_candles_and_labels(self) -> None:
    for item in self._candle_items:
        self._price_plot.removeItem(item)
    self._candle_items.clear()
    for item in self._seq_labels:
        self._price_plot.removeItem(item)
    self._seq_labels.clear()

def _clear_ema_lines(self) -> None:
    if self._ema_line is not None:
        self._price_plot.removeItem(self._ema_line)
        self._ema_line = None
    if self._ema10_line is not None:
        self._price_plot.removeItem(self._ema10_line)
        self._ema10_line = None
    if self._ema60_line is not None:
        self._price_plot.removeItem(self._ema60_line)
        self._ema60_line = None

def _clear_vol_items(self) -> None:
    for item in self._vol_items:
        self._volume_plot.removeItem(item)
    self._vol_items.clear()
```

- [ ] **Step 3: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): update clear methods for dual-plot"
```

---

## Task 5: 调整 fit_view 与 view ranges

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:166-187`, `491-550`

- [ ] **Step 1: 修改 `fit_view()`**

```python
def fit_view(self) -> bool:
    frame = self._latest_frame
    if frame is None or not frame.bars:
        return False
    x_range, y_range = self._view_ranges_for_frame(frame)
    vb = self._price_plot.getViewBox()
    if vb is None:
        return False
    try:
        vb.setRange(xRange=list(x_range), yRange=list(y_range), padding=0)
    except Exception:
        return False
    self._first_frame_fitted = True
    return True
```

- [ ] **Step 2: 修改 `_view_ranges_for_frame`（移除 vol_pad）**

```python
def _view_ranges_for_frame(self, frame: "KlineFrame"):
    bars = frame.bars
    n = len(bars)
    visible_count = min(_FIT_VISIBLE_BARS, n)
    visible_bars = bars[:visible_count]
    visible_ema10 = frame.indicators.ema10[:visible_count]
    visible_ema20 = frame.indicators.ema20[:visible_count]
    visible_ema60 = frame.indicators.ema60[:visible_count]

    y_min = min(b.low for b in visible_bars)
    y_max = max(b.high for b in visible_bars)

    for ema_val in visible_ema10:
        if not math.isnan(ema_val):
            y_min = min(y_min, ema_val)
            y_max = max(y_max, ema_val)
    for ema_val in visible_ema20:
        if not math.isnan(ema_val):
            y_min = min(y_min, ema_val)
            y_max = max(y_max, ema_val)
    for ema_val in visible_ema60:
        if not math.isnan(ema_val):
            y_min = min(y_min, ema_val)
            y_max = max(y_max, ema_val)

    decision = self._pending_decision
    if decision is not None:
        for key in ("entry_price", "take_profit_price", "stop_loss_price"):
            raw = decision.get(key)
            if raw is None:
                continue
            try:
                price = float(raw)
            except (TypeError, ValueError):
                continue
            y_min = min(y_min, price)
            y_max = max(y_max, price)

    span = y_max - y_min
    if span <= 0:
        mid = y_max if y_max != 0 else 1.0
        span = abs(mid) * 0.01 or 1.0
    y_pad = span * _Y_PADDING_RATIO
    y_top = span * _Y_TOP_EXTRA_RATIO

    x_left = float(max(0, n - _FIT_VISIBLE_BARS))
    x_min = x_left - _X_MARGIN_BARS
    x_max = float(n - 1) + _X_MARGIN_BARS
    return (
        (x_min, x_max),
        (y_min - y_pad, y_max + y_pad + y_top),
    )
```

- [ ] **Step 3: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): remove vol_pad from view ranges, fit_view targets price_plot only"
```

---

## Task 6: 调整鼠标交互与 viewportEvent

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:225-291`, `318-369`

- [ ] **Step 1: 修改 `viewportEvent` 中的 axis resize**

所有 `self.getPlotItem()` 改为 `self._price_plot`：

```python
def _axis_right_edge_wx(self) -> float:
    axis = self._price_plot.getAxis("left")
    geom = axis.geometry()
    return float(self.mapFromScene(geom.bottomRight()).x())

def _axis_vertical_range_wy(self) -> tuple[float, float]:
    axis = self._price_plot.getAxis("left")
    geom = axis.geometry()
    return (
        float(self.mapFromScene(geom.topLeft()).y()),
        float(self.mapFromScene(geom.bottomRight()).y()),
    )
```

MouseButtonPress 中：
```python
self._axis_drag_origin_w = self._price_plot.getAxis("left").width()
```

- [ ] **Step 2: 修改 `_on_mouse_moved`**

```python
def _on_mouse_moved(self, pos) -> None:
    frame = self._latest_frame
    if frame is None or not frame.bars:
        self._v_crosshair.hide()
        self._h_crosshair.hide()
        self._tooltip.hide()
        return

    try:
        mouse_point = self._price_plot.vb.mapSceneToView(pos)
    except Exception:
        self._v_crosshair.hide()
        self._h_crosshair.hide()
        self._tooltip.hide()
        return

    x_idx = int(round(mouse_point.x()))
    n = len(frame.bars)
    if x_idx < 0 or x_idx >= n:
        self._v_crosshair.hide()
        self._h_crosshair.hide()
        self._tooltip.hide()
        return

    bar_idx = n - 1 - x_idx
    bar = frame.bars[bar_idx]

    self._v_crosshair.setPos(x_idx)
    self._h_crosshair.setPos(mouse_point.y())
    self._v_crosshair.show()
    self._h_crosshair.show()

    tooltip_html = (
        "<div style='background-color:rgba(13,17,23,0.92); "
        "padding:4px 8px; border:1px solid #30363d; border-radius:4px;'>"
        f"<span style='color:#8b949e'>#{bar.seq}</span>&nbsp;&nbsp;"
        f"<span style='color:#e6edf3'>O</span> {bar.open:.2f}&nbsp;&nbsp;"
        f"<span style='color:#e6edf3'>H</span> {bar.high:.2f}&nbsp;&nbsp;"
        f"<span style='color:#e6edf3'>L</span> {bar.low:.2f}&nbsp;&nbsp;"
        f"<span style='color:{'#22c55e' if bar.close >= bar.open else '#ef4444'}'>"
        f"C</span> {bar.close:.2f}&nbsp;&nbsp;"
        f"<span style='color:#8b949e'>Vol</span> {bar.volume:,.0f}"
        "</div>"
    )
    self._tooltip.setHtml(tooltip_html)

    vb = self._price_plot.getViewBox()
    x_range, y_range = vb.viewRange()
    self._tooltip.setPos(x_range[0], y_range[1])
    self._tooltip.show()
```

- [ ] **Step 3: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): update mouse events for dual-plot"
```

---

## Task 7: 调整决策线与方向标记

**Files:**
- Modify: `pa_agent/gui/chart_widget.py:193-215`, `557-603`

- [ ] **Step 1: 修改 `set_decision`**

```python
def set_decision(self, decision: dict) -> None:
    self._pending_decision = decision
    order_type = decision.get("order_type", _NO_ORDER_TEXT)
    if order_type == _NO_ORDER_TEXT:
        self._overlay.clear_lines(self._price_plot)
        self._clear_direction_marker()
        self._pending_decision = None
        return

    entry = decision.get("entry_price")
    tp = decision.get("take_profit_price")
    sl = decision.get("stop_loss_price")

    if entry is not None and tp is not None and sl is not None:
        try:
            self._overlay.set_lines(self._price_plot, float(entry), float(tp), float(sl))
        except (TypeError, ValueError):
            self._overlay.clear_lines(self._price_plot)
    else:
        self._overlay.clear_lines(self._price_plot)

    self._update_direction_marker()
```

- [ ] **Step 2: 修改 `clear_decision_overlay`**

```python
def clear_decision_overlay(self) -> None:
    self._overlay.clear_lines(self._price_plot)
    self._clear_direction_marker()
    self._pending_decision = None
```

- [ ] **Step 3: 修改 `_update_direction_marker`**

```python
def _update_direction_marker(self) -> None:
    self._clear_direction_marker()
    decision = self._pending_decision
    frame = self._latest_frame
    if decision is None or frame is None:
        return
    if decision.get("order_type", _NO_ORDER_TEXT) == _NO_ORDER_TEXT:
        return

    entry = decision.get("entry_price")
    if entry is None:
        return
    try:
        entry_f = float(entry)
    except (TypeError, ValueError):
        return

    n = len(frame.bars)
    if n == 0:
        return

    long = is_long_direction(decision.get("order_direction"))
    if long is True:
        symbol, color = "▲", (63, 185, 80)
        anchor = (0.5, 1.0)
    elif long is False:
        symbol, color = "▼", (248, 81, 73)
        anchor = (0.5, 0.0)
    else:
        return

    x_pos = float(n - 1)
    marker = pg.TextItem(text=symbol, color=color, anchor=anchor)
    from PyQt6.QtGui import QFont
    font = QFont()
    font.setPointSize(14)
    font.setBold(True)
    marker.setFont(font)
    marker.setPos(x_pos, entry_f)
    self._price_plot.addItem(marker)
    self._direction_items.append(marker)
```

- [ ] **Step 4: Commit**

```bash
git add pa_agent/gui/chart_widget.py
git commit -m "refactor(chart): move decision lines and markers to price_plot"
```

---

## Task 8: 编写集成测试

**Files:**
- Create: `tests/integration/gui/test_chart_widget_split.py`

- [ ] **Step 1: 创建测试文件**

```python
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
        assert cw._volume_plot.vb._xLink == cw._price_plot.vb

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
```

- [ ] **Step 2: 运行测试**

```bash
.venv/Scripts/python.exe -m pytest tests/integration/gui/test_chart_widget_split.py -v
```

Expected: all 6 tests pass.

- [ ] **Step 3: Commit**

```bash
git add tests/integration/gui/test_chart_widget_split.py
git commit -m "test(chart): add integration tests for split-pane chart"
```

---

## Task 9: 手动验证清单

- [ ] **Step 1: 启动程序**

```bash
start "" ".venv\Scripts\pythonw.exe" run.py
```

- [ ] **Step 2: 验证分区显示**

点击「获取数据」，确认：
1. 图表区域分为上下两部分
2. 上方显示 K 线 + EMA 线
3. 下方显示成交量柱（绿色/红色）
4. 两区之间有细线分隔

- [ ] **Step 3: 验证 X 轴联动**

1. 鼠标滚轮缩放 → 上下两区 X 轴同步缩放
2. 拖拽平移 → 上下两区同步平移

- [ ] **Step 4: 验证恢复图表**

点击「恢复图表」→ 价格区正确适配，成交量区自动适配。

- [ ] **Step 5: 验证分析决策线**

提交一次分析 → entry/TP/SL 水平线只显示在价格区。

- [ ] **Step 6: Commit 验证结果（可选）**

如全部通过：
```bash
git commit --allow-empty -m "test(chart): manual smoke tests passed for split-pane"
```

---

## Self-Review

**Spec coverage:**
- ✅ 价格区/成交量区分区显示 → Task 3
- ✅ X 轴联动 → Task 1 (setXLink)
- ✅ 高度比例 70/30 → Task 1 (setRowStretchFactor)
- ✅ fit_view 只调整价格区 → Task 5
- ✅ 移除 vol_pad → Task 5
- ✅ 鼠标交互/十字线 → Task 6
- ✅ 决策线只显示在价格区 → Task 7
- ✅ 可扩展性 → 架构天然支持 (addItem row=2)

**Placeholder scan:** 无 TBD、TODO、"implement later"。

**Type consistency:**
- `OverlayLines.set_lines` / `clear_lines` 参数统一为 `PlotItem`
- `ChartWidget` 内部统一使用 `_price_plot` / `_volume_plot`
- `_on_mouse_moved` 使用 `_price_plot.vb`
- `viewportEvent` 使用 `_price_plot.getAxis("left")`

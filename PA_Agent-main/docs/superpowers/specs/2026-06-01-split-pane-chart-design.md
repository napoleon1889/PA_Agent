# 图表分区显示设计 — K线/成交量子图分离

## 背景

当前 `ChartWidget` 继承自 `pg.PlotWidget`（单 PlotItem），成交量柱通过 `BarGraphItem` 直接叠在价格轴下方区域，与 K 线共享同一个 Y 轴和 ViewBox。这导致：
- 成交量柱挤压价格显示空间
- 用户无法独立查看成交量的绝对量级
- 后续无法扩展 MACD、RSI 等独立指标子图

## 目标

将图表区域拆分为上下两个独立子图：
- **上方**：K 线 + EMA10/20/60 + 序号标签 + 决策线（入场/止损/止盈）
- **下方**：成交量柱（独立的 Y 轴和 ViewBox）
- **X 轴联动**：拖动/缩放任一区域时，两个子图同步跟随
- **可扩展**：后续添加 MACD/RSI 时只需再 add 一个 PlotItem

## 架构

### 核心类改造

```
ChartWidget (pg.GraphicsLayoutWidget)
├── layout: pg.GraphicsLayout
│   ├── row 0: _price_plot (pg.PlotItem) — 70% 高度
│   │   ├── CandleItem[]
│   │   ├── SeqLabelItem[]
│   │   ├── PlotDataItem (EMA10/20/60)
│   │   ├── OverlayLines (entry/TP/SL)
│   │   └── DirectionMarker (▲/▼)
│   └── row 1: _volume_plot (pg.PlotItem) — 30% 高度
│       └── BarGraphItem[] (volume bars)
```

### 关键机制

| 机制 | 实现 |
|------|------|
| X 轴联动 | `_volume_plot.setXLink(_price_plot)` |
| 高度比例 | `layout.setRowStretchFactor(0, 7)` / `setRowStretchFactor(1, 3)` |
| 鼠标交互 | `_on_mouse_moved` 判断鼠标位于哪个 PlotItem，tooltip 按区域显示 |
| fit_view | 只调整 `_price_plot` 的 Y 轴；`_volume_plot` 自动 range |

## 改动清单

### 1. `pa_agent/gui/chart_widget.py`

**类继承**
- `class ChartWidget(pg.PlotWidget)` → `class ChartWidget(pg.GraphicsLayoutWidget)`

**初始化 (`__init__`)**
- 创建 `_price_plot = pg.PlotItem()` 和 `_volume_plot = pg.PlotItem()`
- 配置样式（背景色、网格线等）
- `_volume_plot.setXLink(_price_plot)`
- `layout.setRowStretchFactor(0, 7)` / `(1, 3)`
- 两个 PlotItem 都关闭 Y 轴 auto-range（价格区由 `fit_view` 控制，成交量区后续手动或自动）

**渲染 (`_render_frame`)**
- 拆分逻辑：K线/EMA/标签 → `_price_plot.addItem`；成交量 → `_volume_plot.addItem`
- 移除 `vol_base = min_low - price_span * _VOL_GAP_RATIO` 的价格轴换算
- 成交量柱的 Y 轴直接使用原始 volume 值（0 ~ max_vol）

**清除方法**
- `_clear_candles_and_labels()`：清除 `_price_plot` 中的 items
- `_clear_vol_items()`：清除 `_volume_plot` 中的 items
- `_clear_ema_lines()`：清除 `_price_plot` 中的 EMA lines

**视图适配 (`fit_view`)**
- 只调用 `_price_plot.getViewBox().setRange(...)`
- `_volume_plot` 的 Y 轴通过 `enableAutoRange(y=True)` 自动适配

**鼠标交互 (`_on_mouse_moved`)**
- 判断鼠标位于 `_price_plot` 还是 `_volume_plot`
- 价格区：显示价格 tooltip + 十字线
- 成交量区：显示成交量 tooltip（可选，或保持十字线只在价格区）

**决策线 (`set_decision`)**
- 仍在 `_price_plot` 中绘制 entry/TP/SL 水平线

### 2. `pa_agent/gui/widgets/chart_panel.py`

- 无需结构性改动，`ChartPanel` 仍通过 `chart_widget()` 获取 `ChartWidget` 实例
- Legend 区域可考虑增加 "成交量" 标识（可选）

### 3. `_view_ranges_for_frame` 调整

- 移除 `vol_pad` 计算（成交量不再占用价格 Y 轴空间）
- 只计算价格区的 Y 范围

## 样式

- 价格区与成交量区之间用 1px 分割线 `#30363d` 分隔
- 成交量区背景色与价格区一致 `#0d1117`
- 成交量区底部 X 轴显示 K 线序号/时间标签；价格区隐藏 X 轴标签（避免重复）

## 错误处理

- 保持现有异常处理模式
- 成交量区无数据时不渲染，不报错
- `_volume_plot` 的 ViewBox 为空值时跳过操作

## 测试验证

1. 启动程序 → 点击「获取数据」→ 图表正常显示 K 线和成交量分区
2. 鼠标滚轮缩放 → 两个子图 X 轴同步
3. 拖拽平移 → 两个子图同步
4. 点击「恢复图表」→ 价格区正确适配，成交量区自动适配
5. 提交分析 → 决策线（entry/TP/SL）只显示在价格区
6. 切换品种/周期 → 两个子图正确清空并重绘

# PA Agent Web UI 需求文档

> 版本: 1.0  
> 日期: 2026-06-02  
> 状态: 已实现

---

## 1. 项目背景

PA Agent 是一个基于 PyQt6 的桌面端价格行为（Price Action）AI 交易分析工具。为了支持远程访问和更现代的交互体验，需要新增一个 Web UI 模块，与现有桌面端并行运行。

## 2. 目标

- 在浏览器中提供与桌面端同等功能的交易分析界面
- 支持远程访问（局域网/公网）
- 实时显示 K 线数据流
- 支持 AI 分析决策的实时推送
- 提供设置管理功能

## 3. 技术架构

### 3.1 选型方案

| 层级 | 技术 | 说明 |
|------|------|------|
| 后端框架 | FastAPI | Python ASGI 框架，支持异步 |
| 服务器 | Uvicorn | ASGI 服务器 |
| 前端框架 | Vue 3 (CDN) | 通过 CDN 引入，无需构建工具 |
| 图表 | 原生 Canvas | 自定义 Canvas 绘制 K 线、EMA、成交量 |
| 实时通信 | SSE (Server-Sent Events) | 单向推送实时数据 |
| 状态管理 | Vue 3 Composition API | `ref`/`computed`/`watch` |

### 3.2 为什么选择 CDN 而非构建工具？

- 项目规模适中，不需要复杂的构建流程
- 部署简单，只需启动 Python 服务
- 减少前端依赖管理复杂度

### 3.3 文件结构

```
pa_agent/web/
├── __init__.py
├── main.py              # 启动入口：AppContext.bootstrap() + Uvicorn
├── server.py            # FastAPI app 工厂
├── api/
│   ├── __init__.py
│   ├── data.py          # GET /api/data/snapshot
│   ├── analysis.py      # POST /api/analysis/submit (SSE streaming)
│   ├── settings.py      # GET/POST /api/settings
│   └── stream.py        # SSE /api/stream
├── service/
│   ├── __init__.py
│   ├── data_service.py  # DataService：包装 DataSource + build_live_frame
│   └── analysis_service.py  # AnalysisService：AI 分析包装（占位）
└── static/
    ├── index.html       # 主页面（Vue 3 + Canvas）
    ├── css/
    │   └── app.css      # OKLch 暗色主题样式
    └── js/
        ├── api.js       # HTTP API 封装
        └── stream.js    # SSE 客户端封装
```

## 4. 后端 API 需求

### 4.1 数据快照 `GET /api/data/snapshot`

返回当前 K 线快照，包含 OHLCV 数据和指标。

**响应格式：**
```json
{
  "symbol": "SA2609",
  "timeframe": "1h",
  "bars": [
    {
      "seq": 1,
      "ts_open": 1780326000000,
      "open": 1213.0,
      "high": 1216.0,
      "low": 1212.0,
      "close": 1215.0,
      "volume": 43820.0,
      "closed": true
    }
  ],
  "indicators": {
    "ema10": [...],
    "ema20": [...],
    "ema60": [...],
    "atr14": [...]
  }
}
```

**错误处理：**
- 数据未就绪时返回 `503 Service Unavailable`

### 4.2 实时流 `GET /api/stream`

SSE 端点，每秒推送一次最新的 K 线快照。

**SSE 事件格式：**
```
event: kline_frame
data: {json snapshot}
```

### 4.3 AI 分析 `POST /api/analysis/submit`

提交分析请求，通过 SSE 流式返回分析结果。

**请求体：**
```json
{
  "bar_count": 80,
  "stance": "balanced"
}
```

**SSE 事件流：**
```
event: stage1_reasoning
event: stage1_result
event: stage2_content
event: stage2_decision
event: done
```

### 4.4 设置管理 `GET /api/settings` / `POST /api/settings`

读取和更新应用设置。

**GET 响应：**
```json
{
  "provider": {
    "model": "...",
    "base_url": "...",
    "thinking": false,
    "reasoning_effort": "medium",
    "context_window": 256000
  },
  "general": {
    "analysis_bar_count": 80,
    "refresh_interval_ms": 5000,
    "last_data_source": "rqdata",
    "last_symbol": "SA2609",
    "last_timeframe": "1h",
    "decision_stance": "balanced",
    "context_warning_threshold_pct": 80
  }
}
```

**POST 请求：** 仅接受 `general` 字段的更新，`provider` 字段不通过此端点修改。`api_key` 在 GET 响应中始终被掩码。

## 5. 前端功能需求

### 5.1 页面布局（交易终端风格）

参考设计文档：`docs/trading-analysis-ui-v3-2.html`

页面采用 5 行网格布局：

| 区域 | 高度 | 内容 |
|------|------|------|
| Header | 44px | 品牌、模型状态、设置入口 |
| Flow Bar | 54px | 5 步分析流程指示器 |
| Toolbar | 58px | 数据配置、操作按钮 |
| Workspace | 1fr | 左侧图表 + 右侧 AI 面板 |
| Status Bar | 28px | 状态信息、Token 进度 |

### 5.2 图表面板（左侧）

- **Canvas 绘制**：K 线蜡烛图、EMA 均线、成交量柱状图
- **网格线**：横向 5 条 + 纵向 6 条虚线网格
- **价格轴**：左侧显示价格刻度
- **时间轴**：底部显示时间标签
- **十字线**：鼠标悬停时显示十字光标 + Tooltip
- **Tooltip**：显示 OHLC、涨跌幅、成交量
- **图例**：EMA10 / EMA20 / EMA60 / 涨 / 跌
- **底部信息栏**：操作提示 + 当前价格/EMA 值

**颜色方案（OKLch）：**
- 背景：`oklch(14% 0.008 250)`
- 上涨：`oklch(62% 0.16 145)` 青绿
- 下跌：`oklch(58% 0.18 25)` 橙红
- EMA10：天蓝
- EMA20：金黄
- EMA60：橙红

### 5.3 AI 面板（右侧）

#### 5.3.1 标签页
- **实时**：显示 SSE 流式分析过程
- **决策**：显示最终决策结果（方向、入场、止盈、止损）
- **原始**：显示原始 JSON 数据

#### 5.3.2 摘要条
显示关键决策指标：
- 最终动作（方向）
- 订单类型
- 入场价
- 止盈价
- 止损价

#### 5.3.3 决策视图
- 左侧：决策摘要表格（订单类型、方向、价格）
- 右侧：分析过程文本 + 路径检查列表

#### 5.3.4 追问输入
- 底部输入框 + 发送/清空按钮
- 支持 Enter 键发送

### 5.4 流程指示器（Flow Bar）

5 步状态可视化：
1. **数据** — 数据源连接状态
2. **快照** — K 线快照获取状态
3. **诊断** — AI 阶段一（市场结构诊断）
4. **决策** — AI 阶段二（交易决策）
5. **追问** — 分析完成，可继续追问

状态样式：
- `done`：绿色圆点 + 完成标记
- `active`：蓝色边框 + 脉冲阴影
- `error`：红色圆点
- 默认：灰色边框

### 5.5 工具栏

- **数据来源**：输入框（rqdata / mt5 / tradingview）
- **品种**：输入框（如 SA2609）
- **周期**：输入框（如 1h / 1m / 1d）
- **获取数据**：按钮，手动刷新快照
- **等待最新K线收盘后提交**：复选框
- **提交分析**：主按钮，触发 AI 分析
- **增量分析**：按钮（占位）
- **实时更新**：开关按钮，控制 SSE 流连接

### 5.6 设置弹窗

点击 Header 的"设置"打开模态框：
- 品种
- 周期
- 数据源
- 分析 K 线数
- 保存/取消按钮

## 6. 实时数据流需求

### 6.1 初始加载

页面加载时：
1. 初始化 Canvas
2. 调用 `GET /api/settings` 加载配置
3. 调用 `GET /api/data/snapshot` 加载初始数据并绘制
4. 建立 SSE 连接 `/api/stream`

### 6.2 实时更新

SSE 推送间隔：1 秒

收到新数据时：
1. 更新 `frame` 响应式数据
2. 重绘 Canvas（首次 `setData`，后续 `update` 增量更新）
3. 更新标题栏的品种/周期信息

### 6.3 用户操作

**获取数据**：
- 调用 `GET /api/data/snapshot`
- 刷新图表

**提交分析**：
1. 设置 `analyzing = true`
2. 清空旧决策数据
3. 调用 `POST /api/analysis/submit`
4. 读取 SSE 流，解析事件：
   - `stage1_reasoning` / `stage2_content` → 追加到 reasoningText
   - `stage1_result` → 添加到 streamMessages
   - `stage2_decision` → 保存到 decision
   - `done` → `analyzing = false`
5. Flow Bar 状态自动推进

## 7. 错误处理需求

| 场景 | 行为 |
|------|------|
| 数据服务未初始化 | API 返回 503，前端显示"数据未就绪" |
| 分析服务未初始化 | API 返回 503，前端显示"服务未就绪" |
| SSE 连接断开 | 自动重连（浏览器 EventSource 原生支持） |
| SSE 解析错误 | 忽略该帧，继续接收 |
| 获取数据失败 | Toast 提示"获取数据失败"，状态设为 error |
| 分析失败 | Toast 提示"分析失败"，状态设为 error |

## 8. 性能需求

- 页面加载时间 < 2 秒（本地网络）
- Canvas 重绘频率：1 FPS（SSE 每秒推送）
- 支持同时显示 80 根 K 线
- 最小窗口宽度：1180px

## 9. 部署需求

### 9.1 启动方式

```bash
# 方式1：Python 模块
python -m pa_agent.web_main

# 方式2：命令行（安装后）
pip install -e ".[web]"
pa-agent-web

# 方式3：直接调用
python -c "from pa_agent.web.main import main; main()"
```

### 9.2 配置

- 默认监听：`0.0.0.0:8080`
- 可通过参数指定：`main(host="0.0.0.0", port=8080)`

### 9.3 依赖

```toml
[project.optional-dependencies]
web = [
    "fastapi>=0.110",
    "uvicorn[standard]>=0.29",
    "httpx>=0.27",
]
```

## 10. 测试需求

### 10.1 单元测试

- `tests/unit/web/test_server.py` — 静态文件服务
- `tests/unit/web/test_data_api.py` — 数据快照 API
- `tests/unit/web/test_stream.py` — SSE 流
- `tests/unit/web/test_analysis_api.py` — 分析 API
- `tests/unit/web/test_settings_api.py` — 设置 API

### 10.2 集成测试

- `tests/integration/test_web_e2e.py` — 端到端流程测试

## 11. 已实现功能清单

| 功能 | 状态 |
|------|------|
| FastAPI 骨架 + 静态文件服务 | ✅ |
| 数据服务层 (`DataService`) | ✅ |
| `GET /api/data/snapshot` | ✅ |
| SSE 实时流 `/api/stream` | ✅ |
| AI 分析接口 `/api/analysis/submit` | ✅ |
| 设置管理 `/api/settings` | ✅ |
| 交易终端风格 UI（Header/Flow/Toolbar/Chart/AI/Status） | ✅ |
| Canvas K 线图（蜡烛图 + EMA + 成交量） | ✅ |
| 十字线 + Tooltip | ✅ |
| AI 决策面板（摘要 + 决策 + 实时 + 原始） | ✅ |
| 流程指示器 | ✅ |
| 设置弹窗 | ✅ |
| Toast 通知 | ✅ |
| 启动入口 + AppContext 集成 | ✅ |
| 测试覆盖（13 tests） | ✅ |

---

## 附录

### A. 参考设计

- `docs/trading-analysis-ui-v3-2.html` — 完整 UI 原型（含 Canvas 绘制参考）
- `docs/superpowers/specs/2026-06-01-web-ui-design.md` — 初始设计方案
- `docs/superpowers/plans/2026-06-01-web-ui.md` — 实施计划

### B. 已知限制

1. **分析服务为占位实现** — `AnalysisService` 目前返回 mock 数据，未接入真实的 `TwoStageOrchestrator`
2. **追问功能未实现** — 追问输入框仅显示 Toast 提示
3. **增量分析未实现** — 按钮为占位
4. **模型选择器未接入后端** — Header 的模型显示为静态文本
5. **Token 进度为静态** — 显示 0%，未接入真实的 `SessionTokenLedger`

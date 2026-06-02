# PA Agent Web UI 模块设计文档

**日期**: 2026-06-01  
**技术栈**: FastAPI + Vue 3 (CDN) + Lightweight Charts + SSE  
**方案**: A（轻量 CDN，无构建步骤）

---

## 1. 目标

为 PA Agent 新增一个可选的 Web UI 模块，与现有 PyQt6 桌面端**并行运行**。用户可以通过浏览器远程访问：
- 实时 K 线图表（含 EMA、成交量）
- AI 两阶段分析结果（诊断 + 交易决策）
- 基础设置（数据源、品种、周期）

Web UI **不替代** PyQt6 桌面端，二者共享同一套 `AppContext` 和 `DataSource`。

---

## 2. 架构

```
┌─────────────────────────────────────────────────────────────┐
│                        Browser                              │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │  Vue 3 App  │  │ Lightweight │  │   SSE EventSource   │ │
│  │  (CDN)      │  │   Charts    │  │   /api/stream       │ │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
└─────────┼────────────────┼────────────────────┼────────────┘
          │                │                    │
          ▼                ▼                    ▼
┌─────────────────────────────────────────────────────────────┐
│                     FastAPI Server                          │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │ /api/data   │  │ /api/analysis│  │ /api/stream (SSE)   │ │
│  │ /api/settings│  │ /api/decision │  │                     │ │
│  └──────┬──────┘  └──────┬──────┘  └──────────┬──────────┘ │
└─────────┼────────────────┼────────────────────┼────────────┘
          │                │                    │
          └────────────────┴────────────────────┘
                           │
                           ▼
┌─────────────────────────────────────────────────────────────┐
│                     AppContext (复用)                        │
│  ┌─────────────┐  ┌─────────────┐  ┌─────────────────────┐ │
│  │ DataSource  │  │ TwoStageOrchestrator │  │ Settings      │ │
│  │ (RQData/MT5)│  │ (AI analysis)        │  │ (Pydantic)    │ │
│  └─────────────┘  └─────────────┘  └─────────────────────┘ │
└─────────────────────────────────────────────────────────────┘
```

---

## 3. 模块结构

```
pa_agent/web/
├── __init__.py          # 包入口
├── main.py              # Web 启动入口 (uvicorn + FastAPI)
├── server.py            # FastAPI app 工厂 + 静态文件挂载
├── api/
│   ├── __init__.py
│   ├── data.py          # GET /api/data/snapshot — 最新 K 线帧
│   ├── analysis.py      # POST /api/analysis/submit — 提交分析
│   ├── settings.py      # GET/POST /api/settings
│   └── stream.py        # SSE /api/stream — 实时推送
├── service/
│   ├── __init__.py
│   ├── data_service.py  # 封装 DataSource.latest_snapshot()
│   └── analysis_service.py  # 封装 TwoStageOrchestrator
└── static/
    ├── index.html       # Vue 3 主页面
    ├── css/
    │   └── app.css      # 暗色主题样式
    └── js/
        ├── app.js       # Vue 应用根实例
        ├── chart.js     # Lightweight Charts 封装
        ├── api.js       # HTTP API 客户端
        └── stream.js    # SSE 连接管理
```

---

## 4. API 设计

### 4.1 数据

```
GET /api/data/snapshot
Response:
{
  "symbol": "SA2609",
  "timeframe": "15m",
  "bars": [
    {
      "seq": 1,
      "ts_open": 1780066800000,
      "open": 1214.0,
      "high": 1215.0,
      "low": 1213.0,
      "close": 1214.0,
      "volume": 28112.0,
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

### 4.2 分析

```
POST /api/analysis/submit
Body: { "bar_count": 80, "stance": "balanced" }
Response (streaming SSE):
event: stage1_reasoning
data: { "text": "..." }

event: stage1_result
data: { "diagnosis": "...", "direction_prob": 0.72 }

event: stage2_content
data: { "text": "..." }

event: stage2_decision
data: {
  "order_type": "限价单",
  "order_direction": "做多",
  "entry_price": 1215.0,
  "take_profit_price": 1230.0,
  "stop_loss_price": 1205.0
}

event: done
data: {}
```

### 4.3 实时流

```
GET /api/stream
SSE events:
- event: kline_frame    — 每秒推送最新 K 线帧
- event: decision       — AI 决策结果推送
- event: status         — 数据源状态变化
```

### 4.4 设置

```
GET  /api/settings      → 当前设置 JSON
POST /api/settings      → 更新设置（body: 部分 JSON）
```

---

## 5. 前端组件（Vue 3 CDN）

### 5.1 页面布局

```html
<div id="app">
  <header>PA Agent Web — {{ symbol }} {{ timeframe }}</header>
  <main>
    <section id="chart-container">
      <div ref="chartRef"></div>  <!-- Lightweight Charts -->
    </section>
    <aside id="sidebar">
      <analysis-panel :decision="decision" />
      <settings-panel v-model="settings" />
    </aside>
  </main>
</div>
```

### 5.2 Vue 组件

| 组件 | 职责 |
|---|---|
| `App` | 根组件：管理全局状态（settings、decision）、SSE 连接 |
| `ChartView` | Lightweight Charts 实例管理：K线、EMA线、成交量、 overlay 线 |
| `AnalysisPanel` | 显示 AI 两阶段分析结果（诊断 + 决策卡片） |
| `SettingsPanel` | 数据源、品种、周期、API Key 设置 |
| `StreamStatus` | SSE 连接状态、数据延迟提示 |

### 5.3 状态管理

Vue 3 `reactive()` 全局状态（无需 Pinia/Vuex）：

```javascript
const state = reactive({
  settings: {},           // 用户设置
  frame: null,            // 最新 KlineFrame
  decision: null,         // AI 决策结果
  streamConnected: false, // SSE 连接状态
  analyzing: false,       // 分析进行中
});
```

---

## 6. 数据流

### 6.1 实时 K 线

```
DataSource.latest_snapshot() ──► data_service.get_frame()
                                    │
                                    ▼
                             FastAPI /api/stream (SSE)
                                    │
                                    ▼
                             Vue stream.js EventSource
                                    │
                                    ▼
                             chart.js updateData()
                             Lightweight Charts setData()
```

### 6.2 AI 分析

```
用户点击"分析" ──► POST /api/analysis/submit
                      │
                      ▼
               analysis_service.run()
               TwoStageOrchestrator.submit()
                      │
                      ▼
               SSE event: stage1_reasoning → 显示思考过程
               SSE event: stage1_result    → 显示诊断
               SSE event: stage2_content   → 显示策略内容
               SSE event: stage2_decision  → 显示决策卡片 + 图表 overlay 线
```

---

## 7. SSE 实时推送设计

### 7.1 后端推送器

```python
class StreamPublisher:
    def __init__(self):
        self._queues: list[asyncio.Queue] = []

    async def publish(self, event: str, data: dict):
        for q in self._queues:
            await q.put((event, data))

    async def subscribe(self):
        q = asyncio.Queue()
        self._queues.append(q)
        try:
            while True:
                event, data = await q.get()
                yield f"event: {event}\ndata: {json.dumps(data)}\n\n"
        finally:
            self._queues.remove(q)
```

### 7.2 推送事件类型

| Event | 触发时机 | 前端处理 |
|---|---|---|
| `kline_frame` | RefreshLoop 每秒获取新数据 | 更新图表 |
| `decision` | 两阶段分析完成 | 更新决策面板 + 图表 overlay |
| `status` | 数据源连接/断开/延迟 | 显示状态提示 |
| `error` | 数据源异常 | 显示错误 Toast |

---

## 8. 启动方式

### 8.1 独立启动 Web UI

```bash
# 新增命令
python -m pa_agent.web

# 或
uvicorn pa_agent.web.server:app --host 0.0.0.0 --port 8080
```

### 8.2 与桌面端同时运行

Web UI 作为可选模式：
- `python run.py` → 启动 PyQt6 桌面端（默认）
- `python run.py --web` → 启动 FastAPI Web 服务，不启动 PyQt6

### 8.3 入口点

新增 `pa_agent/web_main.py`：

```python
def main():
    from pa_agent.app_context import AppContext
    from pa_agent.web.server import create_app
    ctx = AppContext.bootstrap()
    app = create_app(ctx)
    uvicorn.run(app, host="0.0.0.0", port=8080)
```

---

## 9. 错误处理

| 场景 | 后端行为 | 前端行为 |
|---|---|---|
| 数据源断开 | SSE `event: status` + `event: error` | 显示红色离线提示，自动重连 SSE |
| AI 分析超时 | SSE `event: error` | Toast 提示"分析超时，请重试" |
| 设置保存失败 | HTTP 400/500 + detail | 表单高亮错误字段 |
| 浏览器断网 | EventSource `onerror` | 指数退避重连，显示"连接中..." |

---

## 10. 测试策略

| 层级 | 内容 |
|---|---|
| 单元测试 | `api/test_data.py` — FastAPI TestClient 测试 API 端点 |
| 单元测试 | `api/test_stream.py` — 测试 SSE 推送格式 |
| 集成测试 | Web + DataSource mock — 端到端数据流验证 |
| 手动测试 | 浏览器打开 `http://localhost:8080`，验证图表 + 分析 |

---

## 11. 里程碑

| 阶段 | 内容 |
|---|---|
| M1 | FastAPI 骨架 + 静态文件 + `/api/data/snapshot` |
| M2 | SSE `/api/stream` + Vue 图表组件（Lightweight Charts）|
| M3 | AI 分析接口 + 决策面板 |
| M4 | 设置面板 + 主题美化 |
| M5 | 测试 + 文档 + 启动脚本 |

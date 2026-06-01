# Web UI — AnalysisService 接入真实 TwoStageOrchestrator 设计文档

> 版本: 1.0  
> 日期: 2026-06-02  
> 状态: 待实现

---

## 1. 背景与目标

### 1.1 现状

- `TwoStageOrchestrator` 是桌面端的核心分析引擎，提供**同步** API：
  - 输入：`KlineFrame`、`CancelToken`、多个回调函数
  - 输出：`AnalysisRecord`
  - 中间结果通过回调（`on_event`、`on_stage1_reasoning`、`on_stage2_content` 等）实时传递
- Web UI 的 `AnalysisService` 目前是**占位实现**，返回 mock 数据：
  - 输出：`AsyncIterator[dict]`（SSE 流式事件）
  - 前端期望事件：`stage1_reasoning`、`stage1_result`、`stage2_content`、`stage2_decision`、`done`
- `AppContext.bootstrap()` 已经初始化了 orchestrator 所需的全部依赖

### 1.2 目标

将 `AnalysisService` 从 mock 接入真实的 `TwoStageOrchestrator`，保持现有 Web API 接口不变，支持：
- 完整的两阶段分析管道（Stage 1 诊断 → Stage 2 决策）
- SSE 流式推送中间结果到前端
- 客户端断开时安全取消分析
- 错误事件流式传递（validation/network/cancel）

**明确排除（后续独立任务）**：
- 增量分析（`incremental_new_bar_count`、`previous_record`）
- 追问功能（follow-up conversation）

---

## 2. 架构设计

### 2.1 整体数据流

```
┌─────────────┐     POST /api/analysis/submit      ┌─────────────────┐
│   Browser   │ ──────────────────────────────────> │   FastAPI       │
│  (Vue UI)   │ <──── SSE: stage1/stage2 events ── │   analysis.py   │
└─────────────┘                                    └────────┬────────┘
                                                            │
                                                            ▼
                                                   ┌─────────────────┐
                                                   │ AnalysisService │
                                                   │   (async gen)   │
                                                   └────────┬────────┘
                                                            │
                    ┌───────────────────────────────────────┼───────────────────────────────────────┐
                    │                                       │                                       │
                    ▼                                       ▼                                       ▼
           ┌─────────────────┐                    ┌─────────────────┐                    ┌─────────────────┐
           │   DataService   │                    │ asyncio.Queue   │                    │ CancelToken     │
           │  get_frame()    │ ── KlineFrame ──> │   (events)      │ <── callbacks ───  │ (threading)   │
           └─────────────────┘                    └─────────────────┘                    └───────┬─────────┘
                                                                                                 │
                                                                                                 ▼
                                                                                        ┌─────────────────┐
                                                                                        │ run_in_executor │
                                                                                        │   (thread)      │
                                                                                        └────────┬────────┘
                                                                                                 │
                                                                                                 ▼
                                                                                        ┌─────────────────┐
                                                                                        │ TwoStageOrchestrator
                                                                                        │   .submit()     │
                                                                                        └─────────────────┘
```

### 2.2 核心组件

#### 2.2.1 DataService 扩展

新增 `get_frame(n: int = 80) -> KlineFrame | None`：

```python
def get_frame(self, n: int = 80) -> KlineFrame | None:
    """Return the latest *n* bars as a KlineFrame, or None if unavailable."""
    bars = self._source.latest_snapshot(n)
    if not bars:
        return None
    return build_live_frame(bars, n, self._symbol, self._timeframe)
```

原有 `get_snapshot()` 保持不变（内部复用 `get_frame()`）。

#### 2.2.2 AnalysisService 重构

```python
class AnalysisService:
    """Bridges the synchronous TwoStageOrchestrator to async SSE events."""

    def __init__(
        self,
        orchestrator: TwoStageOrchestrator | None,
        data_service: DataService | None = None,
    ) -> None:
        self._orch = orchestrator
        self._data_service = data_service

    async def submit(
        self,
        bar_count: int,
        stance: str,
        *,
        cancel_check_interval: float = 0.5,
        is_disconnected: Callable[[], Awaitable[bool]] | None = None,
    ) -> AsyncIterator[dict]:
        """Yield SSE-compatible events from the two-stage analysis pipeline."""
```

**内部实现要点**：

1. **获取 KlineFrame**：调用 `self._data_service.get_frame(bar_count)`，失败时 yield error 事件
2. **创建事件队列**：`asyncio.Queue[str | dict | None]`，None 作为结束哨兵
3. **包装回调函数**：将 orchestrator 的同步回调转换为 queue.put
4. **Executor 中运行**：`asyncio.get_running_loop().run_in_executor(None, self._run_sync, ...)`
5. **取消检查协程**：后台任务定期检查 `is_disconnected()`，断开时调用 `cancel_token.set()`
6. **消费队列**：从 queue 取出事件 yield，收到 None 时结束

**事件映射**：

| Orchestrator 回调 / 事件 | SSE 事件类型 | 说明 |
|--------------------------|-------------|------|
| `on_stage1_reasoning(chunk)` | `stage1_reasoning` | Stage 1 思考过程文本 |
| `on_stage1_content(chunk)` | `stage1_content` | Stage 1 正文内容（通常无） |
| `on_stage2_reasoning(chunk)` | `stage2_reasoning` | Stage 2 思考过程文本 |
| `on_stage2_content(chunk)` | `stage2_content` | Stage 2 正文内容 |
| `OrchestratorEvent.Stage1Started` | `stage1_started` | Stage 1 开始（Flow Bar 状态） |
| `OrchestratorEvent.Stage1Done` | `stage1_done` | Stage 1 完成（Flow Bar 状态） |
| `OrchestratorEvent.Stage2Started` | `stage2_started` | Stage 2 开始（Flow Bar 状态） |
| `OrchestratorEvent.Stage2Done` | `stage2_done` | Stage 2 完成（Flow Bar 状态） |
| `OrchestratorEvent.RecordSaved` | `record_saved` | 记录已保存（Flow Bar 状态） |
| `OrchestratorEvent.Cancelled` | `cancelled` | 用户取消 |
| `OrchestratorEvent.Stage1Failed` | `stage1_failed` | Stage 1 失败状态 |
| `OrchestratorEvent.Stage2Failed` | `stage2_failed` | Stage 2 失败状态 |
| *submit 返回后* | `stage1_result` | Stage 1 诊断结果 JSON |
| *submit 返回后* | `stage2_decision` | Stage 2 决策结果 JSON |
| *submit 返回后* | `error` | 错误详情（含 exception） |
| *submit 返回后* | `done` | 分析流程结束 |

**CancelToken 桥接**：

```python
async def _cancel_watcher(
    cancel_token: CancelToken,
    is_disconnected: Callable[[], Awaitable[bool]] | None,
    interval: float,
) -> None:
    """Periodically check if the client disconnected; if so, signal cancellation."""
    while True:
        await asyncio.sleep(interval)
        if cancel_token.is_set():
            return
        if is_disconnected is not None and await is_disconnected():
            cancel_token.set()
            return
```

**_run_sync 方法**（在 executor 中同步执行，使用 `asyncio.Queue` + `call_soon_threadsafe`）：

```python
def _run_sync(
    self,
    frame: KlineFrame,
    cancel_token: CancelToken,
    event_queue: asyncio.Queue,
    loop: asyncio.AbstractEventLoop,
    bar_count: int,
    stance: str,
) -> None:
    """Run orchestrator.submit() in a thread and push events to the async queue."""

    def _put(item: dict) -> None:
        loop.call_soon_threadsafe(event_queue.put_nowait, item)

    def _on_event(ev: OrchestratorEvent) -> None:
        _put({"event": ev.name})

    def _on_s1_reasoning(text: str) -> None:
        _put({"event": "stage1_reasoning", "text": text})

    def _on_s1_content(text: str) -> None:
        _put({"event": "stage1_content", "text": text})

    def _on_s2_reasoning(text: str) -> None:
        _put({"event": "stage2_reasoning", "text": text})

    def _on_s2_content(text: str) -> None:
        _put({"event": "stage2_content", "text": text})

    try:
        record = self._orch.submit(
            frame=frame,
            cancel_token=cancel_token,
            on_event=_on_event,
            on_stage1_reasoning=_on_s1_reasoning,
            on_stage1_content=_on_s1_content,
            on_stage2_reasoning=_on_s2_reasoning,
            on_stage2_content=_on_s2_content,
        )
    except Exception as exc:
        _put({"event": "error", "type": "unexpected", "message": str(exc)})
        _put(None)
        return

    # submit 返回后，推送最终结果或错误详情
    if record.exception:
        _put({"event": "error", **record.exception})
    else:
        if record.stage1_diagnosis:
            _put({"event": "stage1_result", **record.stage1_diagnosis})
        if record.stage2_decision:
            _put({"event": "stage2_decision", **record.stage2_decision})

    _put({"event": "done"})
    _put(None)  # 结束哨兵
```

**设计说明**：
- 实时流事件（reasoning/content）通过回调实时推入 `asyncio.Queue`
- 状态事件（Stage1Started/Stage1Done 等）通过 `_on_event` 实时推入，供前端 Flow Bar 更新
- 结果事件（stage1_result/stage2_decision）和错误详情在 `submit()` 返回后统一推送，因为此时 `record` 才完整
- 结束哨兵 `None` 通知 async generator 停止消费

### 2.3 analysis.py 端点更新

```python
@router.post("/submit")
async def submit(request: Request, req: SubmitRequest) -> StreamingResponse:
    service: AnalysisService | None = getattr(request.app.state, "analysis_service", None)
    if service is None:
        raise HTTPException(status_code=503, detail="Analysis service not initialized")

    async def _event_stream() -> AsyncIterator[str]:
        async for event in service.submit(
            req.bar_count,
            req.stance,
            is_disconnected=request.is_disconnected,
        ):
            yield f"event: {event['event']}\ndata: {json.dumps(event)}\n\n"

    return StreamingResponse(_event_stream(), media_type="text/event-stream")
```

### 2.4 main.py 启动更新

```python
def main(host: str = "0.0.0.0", port: int = 8080) -> None:
    ctx = AppContext.bootstrap()
    data_service = DataService(
        ctx.data_source,
        symbol=ctx.settings.general.last_symbol,
        timeframe=ctx.settings.general.last_timeframe,
    )

    # 创建真实的 orchestrator
    from pa_agent.orchestrator.two_stage import TwoStageOrchestrator
    orchestrator = TwoStageOrchestrator(
        client=ctx.client,
        assembler=ctx.assembler,
        router=ctx.router,
        validator=ctx.validator,
        pending_writer=ctx.pending_writer,
        exp_reader=ctx.exp_reader,
        settings=ctx.settings,
    )

    analysis_service = AnalysisService(
        orchestrator=orchestrator,
        data_service=data_service,
    )
    app = create_app(data_service=data_service, analysis_service=analysis_service)
    uvicorn.run(app, host=host, port=port)
```

---

## 3. 错误处理

### 3.1 服务端错误事件

| 场景 | SSE 事件 | 前端行为 |
|------|---------|---------|
| 数据未就绪（无 KlineFrame） | `error` + `message` | Toast 提示，Flow Bar 状态设为 error |
| Stage 1 validation 失败 | `error` + `stage: stage1` + 详细 message | 显示错误详情，Flow Bar stage3 变红 |
| Stage 2 validation 失败 | `error` + `stage: stage2` + 详细 message | 显示错误详情，Flow Bar stage4 变红 |
| 网络错误 | `error` + `type: network_error` | Toast 提示重试 |
| 用户取消 | `cancelled` | Flow Bar 重置，Toast"已取消" |

### 3.2 异常传播

- `orchestrator.submit()` 内部的网络错误已被捕获并转化为 `StageXFailed` 事件
- 未预料的异常（如代码 bug）在 executor 中抛出，需要通过 `asyncio.Future` 捕获并转化为 `error` 事件

---

## 4. 前端适配

前端当前已经支持的事件类型：
- `stage1_reasoning` / `stage2_content` → `reasoningText`
- `stage1_result` → `streamMessages`
- `stage2_decision` → `decision`
- `done` → `analyzing = false`

**新增需要处理的事件**：
- `stage1_content` — 与 `stage1_reasoning` 类似，追加到 reasoningText
- `stage2_reasoning` — 与 `stage2_content` 类似，追加到 reasoningText
- `stage1_started` / `stage1_done` / `stage2_started` / `stage2_done` / `record_saved` — Flow Bar 状态推进
- `stage1_failed` / `stage2_failed` — Flow Bar 对应阶段变红
- `error` — 显示 Toast，设置 `errorMessage`
- `cancelled` — 设置 `analyzing = false`，Flow Bar 重置

---

## 5. 测试策略

### 5.1 单元测试

1. **DataService.get_frame()** — 验证返回 KlineFrame 类型正确
2. **AnalysisService.submit() 集成 mock orchestrator** — 使用 mock orchestrator（模拟回调调用顺序），验证 async generator 产出正确的事件序列
3. **取消机制** — 模拟 `is_disconnected()` 返回 True，验证 cancel_token.set() 被调用

### 5.2 集成测试

1. **E2E 完整流程** — 启动服务，提交分析，验证 SSE 流包含 stage1/stage2 事件
2. **错误场景** — 模拟数据未就绪，验证返回 error 事件

---

## 6. 实现顺序

1. **DataService 扩展** — 添加 `get_frame()`，重构 `get_snapshot()` 复用它
2. **AnalysisService 重构** — 接入真实 orchestrator，实现 async generator + cancel 桥接
3. **main.py 更新** — 创建 TwoStageOrchestrator 实例并传入
4. **前端适配** — 处理新增的 error/cancelled/stage1_content/stage2_reasoning 事件
5. **测试** — 单元测试 + E2E 测试

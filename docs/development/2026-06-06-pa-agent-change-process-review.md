# PA Agent 变更过程审查与开发文档

日期：2026-06-06  
分支：`codex/integrate-upstream-0.992`  
基线提交：`83bdfe21 checkpoint: preserve decision panel and normalizer fixes`  
当前 HEAD：`e62013d2 fix: recover data source after settings changes`  
范围：本文件记录从基线提交到当前分支 HEAD 的完整开发过程、主要设计决策、验证结果和剩余风险。

---

## 1. 总体目标

本轮开发的核心目标是把 PA Agent 从“已有 GUI/分析模式修复”推进到一个更稳定、可回退、可审查的状态：

1. 集成远端 `0.992` 中有价值的确定性决策前置检查能力。
2. 修复 Stage2 输出规范化导致的原始分析过程报错。
3. 稳定 Web API 拆分后的 follow-up、analysis、cancel、events、sources 等服务边界。
4. 将新 WebUI 的 Vue/Vite 源码纳入版本控制，避免只有构建产物、无法维护。
5. 修复数据源在启动失败、切换配置、License 更新后无法恢复的问题。
6. 为后续合并、回退、继续开发提供明确文档和验证依据。

---

## 2. 当前提交时间线

| 顺序 | 提交 | 主题 | 作用 |
|---:|---|---|---|
| 1 | `812853da` | `integrate upstream deterministic decision preflight` | 集成确定性决策节点、数据预检和不足数据事件。 |
| 2 | `3958f192` | `fix stage2 validation normalization edge cases` | 修复 Stage2 `features_used`、中文节点回答映射等规范化问题。 |
| 3 | `d06e1cab` | `fix: restore followup api compatibility` | 修复 Web follow-up API 在旧式 `create_app(analysis_service=svc)` 场景下 503 的兼容性回归。 |
| 4 | `b2c991ad` | `refactor: stabilize web api service split` | 稳定 Web API/Service 拆分，补齐 latest、cancel、events、sources 等服务边界。 |
| 5 | `3a0f81f7` | `chore: contain web ui artifacts` | 明确 WebUI 构建产物和本地运行文件的 Git 边界。 |
| 6 | `cee395aa` | `feat: add maintainable webui frontend source` | 纳入 Vue/Vite WebUI 源码，修复 type-check/build 问题。 |
| 7 | `034f3ca2` | `docs: add stabilization execution plan` | 增加稳定化执行计划。 |
| 8 | `e62013d2` | `fix: recover data source after settings changes` | 修复数据源未连接、切换配置后无法恢复，并优化 GUI 错误提示。 |

---

## 3. 阶段一：确定性决策前置检查

### 背景

远端 `0.992` 中包含更系统的交易决策节点与预检逻辑。本地项目已有大量 GUI 和分析模式修复，且远端仓库历史与本地历史无共同 merge base，因此没有直接 merge，而是选择性集成。

### 主要变更

新增或更新：

- `PA_Agent-main/pa_agent/ai/cycle_enums.py`
- `PA_Agent-main/pa_agent/ai/decision_nodes.py`
- `PA_Agent-main/pa_agent/orchestrator/two_stage.py`
- `PA_Agent-main/pa_agent/util/threading.py`
- `PA_Agent-main/pa_agent/gui/main_window.py`
- `PA_Agent-main/tests/unit/test_decision_nodes_preflight.py`
- `PA_Agent-main/tests/unit/test_decision_nodes_judges.py`
- `PA_Agent-main/tests/unit/test_decision_nodes_orchestrator.py`

### 行为变化

- 在 Stage1/Stage2 正式分析前执行 `check_preflight_data(frame)`。
- 当 K 线数据不足时，不再继续消耗 AI 调用，而是保存 partial record 并发出 `OrchestratorEvent.InsufficientData`。
- GUI 新增“数据不足”状态展示。
- 集成测试 fixture 的 K 线数量从 5 根扩展到 25 根，避免误触发预检失败。

### 验证

通过：

```powershell
python -m pytest tests\unit\test_decision_nodes_preflight.py tests\unit\test_decision_nodes_judges.py tests\unit\test_decision_nodes_orchestrator.py -q
python -m compileall pa_agent\ai\cycle_enums.py pa_agent\ai\decision_nodes.py pa_agent\orchestrator\two_stage.py pa_agent\util\threading.py pa_agent\gui\main_window.py
```

---

## 4. 阶段二：Stage2 输出规范化修复

### 背景

用户提供了“原始过程分析出错”的报错文本，核心问题是模型输出未完全符合 Stage2 schema：

- `next_bar_prediction.features_used` 输出了不允许的 `"bar_by_bar_summary"`。
- `decision_trace.1.answer` 输出了 `"普通交易区间"`，但 schema 期望节点回答枚举。

### 主要变更

修改：

- `PA_Agent-main/pa_agent/ai/stage2_normalizer.py`
- `PA_Agent-main/pa_agent/ai/trace_normalize.py`
- `PA_Agent-main/tests/unit/test_stage2_normalizer.py`

### 行为变化

- `features_used` 会过滤未知值，同时保留必要的 `stage1_diagnosis`。
- 节点 `6.2` 增加中文区间类型映射：
  - `普通交易区间` -> `("是", "trading_range")`
  - `趋势型交易区间` -> `("是", "trending_tr")`
- 节点级回答映射在 strict 模式下也会应用，避免有效中文业务标签被 schema 拒绝。

### 验证

通过：

```powershell
python -m pytest tests\unit\test_stage2_normalizer.py -q
python -m compileall pa_agent\ai\stage2_normalizer.py pa_agent\ai\trace_normalize.py
```

---

## 5. 阶段三：Web API 拆分与 follow-up 兼容性

### 背景

Web API 被拆分为多个 router/service 后，旧测试和轻量嵌入场景出现 follow-up 503：

- 旧代码允许 `create_app(analysis_service=svc)` 后直接使用 `_chat_session`。
- 新代码只在显式传入 `followup_service` 时可用。

### 主要变更

修改或新增：

- `PA_Agent-main/pa_agent/web/server.py`
- `PA_Agent-main/pa_agent/web/api/followup.py`
- `PA_Agent-main/pa_agent/web/service/followup_service.py`
- `PA_Agent-main/tests/unit/web/test_followup_api.py`

### 行为变化

- 当 `create_app()` 未显式传入 `followup_service`，但传入了 `analysis_service`，会自动创建 `FollowupService` 并接入旧 `_chat_session`。
- 旧式测试、轻量 app factory 和正式 AppContext wiring 都可继续工作。

### 验证

通过：

```powershell
python -m pytest tests\unit\web\test_followup_api.py -q
python -m pytest tests\unit\web -q
```

---

## 6. 阶段四：Web API/Service 稳定化

### 背景

Web API 拆分后需要确保各路由之间共享状态一致：

- `analysis_latest_service`
- `cancel_registry`
- `data_source_service`
- `events_service`
- `followup_service`

### 主要变更

新增或整理：

- `PA_Agent-main/pa_agent/web/api/analysis_submit.py`
- `PA_Agent-main/pa_agent/web/api/analysis_latest.py`
- `PA_Agent-main/pa_agent/web/api/cancel.py`
- `PA_Agent-main/pa_agent/web/api/events.py`
- `PA_Agent-main/pa_agent/web/api/sources.py`
- `PA_Agent-main/pa_agent/web/service/analysis_latest_service.py`
- `PA_Agent-main/pa_agent/web/service/cancel_service.py`
- `PA_Agent-main/pa_agent/web/service/data_source_service.py`
- `PA_Agent-main/pa_agent/web/service/events_service.py`

### 行为变化

- `create_app()` 对 lightweight test harness 更友好。
- `cancel_registry` 优先复用 `analysis_service.cancel_registry`，避免提交和取消使用不同 registry。
- `/api/analysis/latest` 有 fallback service，不再轻易 503。
- `/api/data/sources` 有独立服务枚举数据源。

### 验证

通过：

```powershell
python -m pytest tests\unit\web -q
python -m compileall pa_agent\web
```

---

## 7. 阶段五：WebUI 源码与构建链路

### 背景

项目中存在已构建的 `pa_agent/web/static/webui`，但新 WebUI 的 Vue/Vite 源码目录未纳入版本控制。这会导致后续无法可靠重建、审查和修改 WebUI。

### 主要变更

新增：

- `PA_Agent-main/pa_agent/webui-frontend/`
  - Vue 3
  - Vite 5
  - TypeScript
  - Vitest
  - 组件、stores、views、router、styles

修改：

- `PA_Agent-main/pa_agent/webui-frontend/vite.config.ts`
- `PA_Agent-main/pa_agent/webui-frontend/tsconfig.json`
- `PA_Agent-main/pa_agent/webui-frontend/src/views/DecisionView.vue`
- `PA_Agent-main/pa_agent/webui-frontend/src/stores/settings.ts`
- `PA_Agent-main/pa_agent/webui-frontend/src/stores/decision.ts`

### 发现与修复

1. `DecisionView.vue` 和部分 store 文件存在编码损坏，导致 `vue-tsc` 无法解析。
2. `tsconfig.json` 将 `*.test.ts` 纳入生产 type-check，导致大量测试类型问题阻塞 build。
3. Vite `base` 原来指向 `/static/webui/`，但后端 `web/main.py` 将 Vite `dist` 挂载到 `/webui`，两者不一致。

修复后：

- 生产 type-check 只检查生产源码。
- WebUI build 输出资源路径改为 `/webui/assets/...`。
- 前端源码和测试全部可纳入版本控制。

### 验证

通过：

```powershell
npm.cmd run type-check
npm.cmd test -- --run
npm.cmd run build
```

结果：

- Vitest：`287 passed`
- TypeScript：通过
- Vite build：通过

---

## 8. 阶段六：数据源恢复与 RQData 错误提示

### 背景

用户反馈“数据源出错”，GUI 日志显示：

```text
Initial data source subscription failed: RQData init failed: user auth failed! code: 404 message: License Key 不存在或用户未绑定 License
```

进一步用本地 API 复现：

```powershell
Invoke-RestMethod -Uri http://127.0.0.1:8080/api/data/snapshot
```

返回：

```text
Not connected — call connect() first
```

### 根因

这是两层问题：

1. 当前 RQData License 本身被服务端拒绝，代码无法绕过认证。
2. 启动阶段 RQData 连接失败后，后端仍继续运行，但后续 `/api/data/snapshot` 只调用 `latest_snapshot()`，没有重新 `connect()+subscribe()`，导致即使用户之后修正设置，也可能需要重启才能恢复。

### 主要变更

修改：

- `PA_Agent-main/pa_agent/web/service/data_service.py`
- `PA_Agent-main/pa_agent/web/api/settings.py`
- `PA_Agent-main/pa_agent/gui/main_window.py`
- `PA_Agent-main/tests/unit/web/test_data_service.py`
- `PA_Agent-main/tests/unit/web/test_settings_api.py`

### 行为变化

- `DataService.get_frame()` 遇到 `Not connected` 时会尝试 `connect()+subscribe()` 后重试一次。
- `DataService.apply_settings()` 支持：
  - 应用新的 symbol/timeframe
  - 应用 RQData License
  - 应用 TradingView exchange
  - 当 `last_data_source` 改变时重建底层 DataSource
- `/api/settings` 保存设置后会调用 `apply_settings()`，并在数据源连接失败时返回 `data_source_error`，但不阻止设置保存。
- GUI 将 RQData License 错误显示为更清楚的提示：

```text
RQData License Key 无效或未绑定。请在设置中更新有效 License，或切换到 TradingView/MT5 数据源。
```

### 验证

通过：

```powershell
python -m pytest tests\unit\web\test_data_service.py tests\unit\web\test_settings_api.py tests\unit\web\test_data_api.py -q
python -m pytest tests\unit\web -q
python -m compileall pa_agent\web\service\data_service.py pa_agent\web\api\settings.py pa_agent\gui\main_window.py
```

结果：

- Web 单测：`82 passed`
- 编译检查：通过

---

## 9. 当前验证汇总

已经通过的目标验证：

```powershell
python -m pytest tests\unit\web -q
python -m pytest tests\unit\test_stage2_normalizer.py tests\unit\test_decision_nodes_preflight.py tests\unit\test_decision_nodes_judges.py tests\unit\test_decision_nodes_orchestrator.py -q
python -m compileall pa_agent\web\service\data_service.py pa_agent\web\api\settings.py pa_agent\gui\main_window.py
npm.cmd run type-check
npm.cmd test -- --run
npm.cmd run build
```

已确认通过的测试规模：

- Web 单测：`82 passed`
- AI/决策回归：`88 passed`
- WebUI Vitest：`287 passed`
- WebUI TypeScript：通过
- WebUI build：通过

---

## 10. 未完全解决的问题与风险

### 10.1 RQData License 仍需用户处理

代码已经改善恢复能力和提示文案，但如果 License 本身无效，RQData 仍无法连接。

处理方式：

1. 在设置中填写有效 RQData License Key。
2. 或临时切换到 TradingView / MT5 数据源。
3. 修改配置后重启当前旧进程，或使用新代码重新启动应用。

### 10.2 全量 unit suite 仍有环境类失败

此前执行：

```powershell
python -m pytest tests\unit -q
```

仍出现大量非本轮代码直接引入的问题，包括：

- 缺 `pytest-qt` / `qtbot`
- 缺 `tvDatafeed`
- 缺 `jsonschema`
- 某些沙箱/权限导致的 `PermissionError`

这些需要单独做“测试环境依赖整理”任务，不能把当前分支直接标记为全量绿。

### 10.3 未跟踪本地目录

当前仍有未跟踪本地目录：

```text
.claude/
PA_Agent-main - 副本/
PA_Agent-main/.claude/settings.local.json
PA_Agent-main/.tmp/
```

这些未纳入提交，建议保持本地化或加入合适 ignore 规则，避免误提交。

---

## 11. 合并建议

当前分支已经形成多个清晰提交，适合继续做本地合并前审查。建议路线：

1. 如果目标是合并稳定功能：
   - 优先合并 `812853da` 到 `e62013d2` 的整条分支。
   - 合并前确认 RQData License 问题属于本地配置，不阻塞代码合并。

2. 如果只想保守引入 AI 修复：
   - cherry-pick `812853da` 和 `3958f192`。
   - 暂缓 WebUI 和 Web API 拆分。

3. 如果要上线 WebUI：
   - 保留 `cee395aa`。
   - 明确部署时是否需要运行 `npm install && npm run build`。
   - 当前已跟踪旧的 `static/webui` 构建产物，但 Vite 源码构建路径已改为 `/webui`。

---

## 12. 回退策略

每个阶段都是单独提交，便于回退：

- 数据源恢复问题：回退 `e62013d2`
- WebUI 源码问题：回退 `cee395aa`
- Web API 拆分问题：回退 `b2c991ad` 和 `d06e1cab`
- Stage2 规范化问题：回退 `3958f192`
- 决策预检问题：回退 `812853da`

建议优先使用 `git revert <commit>`，不要使用 `git reset --hard`，以免丢失用户本地改动。

---

## 13. 当前结论

本轮项目开发已经完成以下交付：

- AI 决策预检能力已集成。
- Stage2 原始分析过程报错已修复。
- Web API 拆分后的关键兼容性已恢复。
- WebUI 源码已纳入版本控制并能 type-check/test/build。
- 数据源启动失败后的恢复能力已增强。
- RQData License 错误在 GUI 中会显示为更明确的用户提示。
- 开发过程和执行计划已有文档记录。

仍需单独处理：

- RQData 有效 License 配置。
- 全量 unit suite 的依赖/环境整理。
- 是否合并到 `main` 或继续保持分支审查。

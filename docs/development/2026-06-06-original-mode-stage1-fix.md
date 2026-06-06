# PA Agent 原始模式 Stage1 修复记录

日期：2026-06-06  
范围：原始分析过程、Stage1 提示词装配、TwoStageOrchestrator 分析模式传递、单元测试补充  
状态：已实现，针对性验证通过

---

## 1. 背景

用户在 GUI 中选择的是“原始模式”，但阶段一分析仍出现校验失败。用户提供的模型思考内容中出现了类似表述：

```text
程序已经判定§1.1为"是"，我不需要重复判断。
```

这说明原始模式的 Stage1 提示词里混入了优化模式的“程序预填充节点、AI 不输出”语义。结果是模型在最终 JSON 中省略了原始模式校验仍然要求的 `gate_trace` 节点，导致阶段一无法进入阶段二。

---

## 2. 根因

原始模式和优化模式的职责边界不够清晰：

- 优化模式允许程序预先计算部分闸门节点，用于减轻模型分析压力。
- 原始模式应尽量复刻上游原始分析过程，由 AI 完整输出阶段一闸门节点。
- 修复前，Stage1 prompt 在原始模式下仍可能包含“程序预填充节点判断依据”或等价暗示。
- `TwoStageOrchestrator` 在构建 Stage1 消息时未把当前 `analysis_mode` 显式传给 `PromptAssembler`，导致 Stage1 不能按模式差异生成提示词。

因此，原始模式下模型可能认为 `1.1`、`2.3`、`2.4` 等节点已经由程序处理，无需写入最终 JSON；但校验器仍要求这些节点存在。

---

## 3. 修复内容

### 3.1 Stage1 提示词按模式分流

文件：

- `PA_Agent-main/pa_agent/ai/prompt_assembler.py`

新增 `_stage1_output_reminder_for_mode(analysis_mode)`：

- `optimized`：保留既有 `_STAGE1_OUTPUT_REMINDER` 和程序预填充提示。
- `original`：追加“原始分析过程闸门硬规则”，覆盖任何相反描述。

原始模式新增硬规则要求：

- 不允许用“程序已经判定 / 由程序填充 / AI 不输出”作为省略 `gate_trace` 节点的理由。
- 即使思考中认为某节点已被程序预判，最终 JSON 仍必须显式写出。
- 当 `gate_result="proceed"` 时，`gate_trace` 至少包含：
  `0.1`、`0.2`、`1.1`、`1.2`、`1.3`、`2.1`、`2.2`、`2.3`、`2.4`、`2.5`。
- 特别强调不能跳过 `0.1`、`0.2`、`1.1`、`2.3`、`2.4`。

### 3.2 Stage1 构建接口增加 analysis_mode

文件：

- `PA_Agent-main/pa_agent/ai/prompt_assembler.py`

调整接口：

- `build_stage1(frame, *, analysis_mode="original")`
- `build_incremental_stage1(frame, previous_record, new_bar_count, *, analysis_mode="original")`
- `_build_stage1_user_prompt(..., analysis_mode="original")`
- `_build_incremental_stage1_user_prompt(..., analysis_mode="original")`
- `_build_incremental_stage1_continuation_user_prompt(..., analysis_mode="original")`

行为：

- 原始模式不注入 `_render_program_prefill_hint(frame)`。
- 优化模式继续注入程序预填充提示。

### 3.3 Orchestrator 传递当前分析模式

文件：

- `PA_Agent-main/pa_agent/orchestrator/two_stage.py`

调整：

- 在 Stage1 消息构建前读取 `settings.general.analysis_mode`。
- 将 `analysis_mode` 传入 `build_stage1()` 或 `build_incremental_stage1()`。
- Stage2 继续复用同一个 `analysis_mode` 变量，避免前后阶段模式不一致。

---

## 4. 测试补充

文件：

- `PA_Agent-main/tests/unit/test_prompt_assembler.py`

新增测试：

- `test_stage1_original_mode_requires_full_gate_trace`
- `test_stage1_optimized_mode_keeps_program_prefill_hint`

覆盖点：

- 原始模式提示词包含“原始分析过程闸门硬规则”。
- 原始模式提示词明确包含关键节点 `0.1`、`0.2`、`1.1`、`2.3`、`2.4`。
- 原始模式不包含“程序预填充节点判断依据”。
- 优化模式仍保留“程序预填充节点判断依据”。
- 优化模式不包含原始模式硬规则。

---

## 5. 验证结果

针对性验证通过：

```powershell
python -m pytest tests\unit\test_prompt_assembler.py::test_stage1_output_reminder_present tests\unit\test_prompt_assembler.py::test_stage1_original_mode_requires_full_gate_trace tests\unit\test_prompt_assembler.py::test_stage1_optimized_mode_keeps_program_prefill_hint tests\unit\test_analysis_modes.py -q --basetemp=.tmp\pytest-original-stage1-mode
```

结果：

```text
7 passed
```

编译检查通过：

```powershell
python -m compileall pa_agent\ai\prompt_assembler.py pa_agent\orchestrator\two_stage.py
```

---

## 6. 相关但未在本次修复中处理的问题

执行更大范围相关测试时出现 4 个失败：

```powershell
python -m pytest tests\unit\test_prompt_assembler.py tests\unit\test_analysis_modes.py tests\unit\test_stage1_normalizer.py tests\unit\test_coherence_checks.py -q --basetemp=.tmp\pytest-original-stage1-related
```

失败分类：

- `test_stage2_continuation_omits_stage1_user_prompt`
- `test_previous_prediction_rendered_in_incremental_mode`
- `test_unpredictable_previous_prediction_renders_note`

这 3 个失败来自测试仍按旧的 4-message Stage2 continuation 结构断言；当前代码实际为 3-message 结构，这是此前为提升上下文缓存命中率所做的设计。该问题属于测试契约滞后，不属于本次原始模式 Stage1 修复。

- `test_structural_inside_outside_mismatch_still_errors_in_strict`

该失败涉及 K 线逐棒一致性严格校验规则，属于另一个校验逻辑问题，未纳入本次修复范围。

---

## 7. 对准确性的影响

本次修复不会降低原始模式准确性，方向上是恢复原始模式完整性：

- 原始模式不再依赖程序预填充来省略 AI 输出节点。
- 模型必须完整走原始阶段一闸门链路，减少“思考里跳过、JSON 缺字段”的失败。
- 优化模式仍保留程序计算节点，用于减轻模型压力和提高速度。

也就是说，本次改动把“原始分析过程”和“优化分析过程”的边界重新拉清楚：

- 原始模式：完整输出，偏上游复刻和可审计。
- 优化模式：程序辅助，偏速度、缓存率和成本优化。

---

## 8. 回退方式

本次涉及文件较少，可按文件级别回退：

- `PA_Agent-main/pa_agent/ai/prompt_assembler.py`
- `PA_Agent-main/pa_agent/orchestrator/two_stage.py`
- `PA_Agent-main/tests/unit/test_prompt_assembler.py`

如需回退，建议使用 `git restore` 或 `git revert` 具体提交，不建议使用 `git reset --hard`，避免覆盖用户本地其它开发改动。

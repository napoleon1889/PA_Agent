# Original Analysis Upstream Parity Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Make `原始分析过程` match upstream analysis behavior while keeping local speed/cost/repair changes only in `优化分析过程`.

**Architecture:** Pass `analysis_mode` from `TwoStageOrchestrator` into validation. Keep upstream-compatible parsing, normalization, and coherence behavior as the original-mode default. Gate local compact prompt and extra repair/sync behavior behind `analysis_mode == "optimized"`.

**Tech Stack:** Python, pytest, existing PA Agent orchestrator, prompt assembler, JSON validator, stage normalizers, coherence checks.

---

### Task 1: Add Regression Tests For Mode Isolation

**Files:**
- Modify: `PA_Agent-main/tests/unit/test_analysis_modes.py`
- Modify: `PA_Agent-main/tests/unit/test_stage2_normalizer.py`
- Modify: `PA_Agent-main/tests/unit/test_json_validator_quote_repair.py`

- [ ] Add tests that original mode uses `build_stage2_continuation` and optimized mode uses `build_stage2_optimized`.
- [ ] Add tests that original mode does not apply local no-order/10.3 synchronization, while optimized mode does.
- [ ] Add tests that original mode accepts upstream-style Stage2 plain-prose fallback/embedded fenced JSON behavior where upstream does.
- [ ] Run targeted tests and verify at least one new test fails before production changes.

### Task 2: Thread `analysis_mode` Through Validation

**Files:**
- Modify: `PA_Agent-main/pa_agent/orchestrator/two_stage.py`
- Modify: `PA_Agent-main/pa_agent/ai/json_validator.py`

- [ ] Add an `analysis_mode: Literal["original", "optimized"] | str = "original"` keyword to `JsonValidator.validate`.
- [ ] In `TwoStageOrchestrator.submit`, pass the selected mode into Stage 2 validation.
- [ ] Keep Stage 1 validation upstream-compatible unless a later optimized-only requirement explicitly needs a Stage 1 split.

### Task 3: Restore Upstream Behavior For Original Mode

**Files:**
- Modify: `PA_Agent-main/pa_agent/ai/json_validator.py`
- Modify: `PA_Agent-main/pa_agent/ai/stage2_normalizer.py`
- Modify: `PA_Agent-main/pa_agent/ai/coherence_checks.py`

- [ ] Make original mode use upstream JSON extraction/repair behavior.
- [ ] Make original mode use upstream Stage2 normalization and coherence behavior.
- [ ] Move local stricter or extra repair behavior behind `analysis_mode == "optimized"`.
- [ ] Preserve existing public APIs by defaulting direct helper calls to original mode.

### Task 4: Verify Both Modes

**Files:**
- Test only.

- [ ] Run `python -m pytest tests/unit/test_analysis_modes.py tests/unit/test_json_validator_quote_repair.py tests/unit/test_stage2_normalizer.py -q`.
- [ ] Run `python -m pytest tests/unit/test_stage2_normalizer.py tests/unit/test_decision_nodes_preflight.py tests/unit/test_decision_nodes_judges.py tests/unit/test_decision_nodes_orchestrator.py -q`.
- [ ] Run the real-record replay script if time permits to confirm historical records still load and normalize.

### Task 5: Report Results

**Files:**
- No code files.

- [ ] Summarize exact files changed.
- [ ] Report which tests passed and any skipped environment-dependent tests.
- [ ] Call out remaining risk if any upstream/local behavior cannot be separated cleanly.

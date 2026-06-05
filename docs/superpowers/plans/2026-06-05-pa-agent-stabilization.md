# PA Agent Stabilization Implementation Plan

> **For agentic workers:** REQUIRED SUB-SKILL: Use superpowers:subagent-driven-development (recommended) or superpowers:executing-plans to implement this plan task-by-task. Steps use checkbox (`- [ ]`) syntax for tracking.

**Goal:** Stabilize the current PA Agent branch by fixing the Web follow-up regression, validating the Web split, preserving the committed AI/decision fixes, and preparing a safe merge path.

**Architecture:** Keep the already committed AI/decision-node changes intact and isolate the remaining work to Web API/Web UI compatibility. The first fix restores backward compatibility for lightweight `create_app(analysis_service=svc)` callers by auto-wiring `FollowupService` from the existing analysis session. Later tasks verify the Web split, decide which frontend artifacts belong in Git, and commit only coherent units.

**Tech Stack:** Python 3, FastAPI, pytest, PyQt-side PA Agent services, existing `FollowupService`, existing Git workflow on branch `codex/integrate-upstream-0.992`.

---

## File Structure

- Modify: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/server.py`
  - Responsibility: FastAPI app factory and service wiring. Add backward-compatible follow-up service construction when no explicit `followup_service` is passed.
- Modify: `D:/code/PA_Agent/PA_Agent-main/tests/unit/web/test_followup_api.py`
  - Responsibility: Follow-up API contract tests. Add one focused test proving `create_app(analysis_service=svc)` auto-wires the active `_chat_session`.
- Inspect only: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/followup.py`
  - Responsibility: SSE route behavior. Do not change unless the server wiring fix cannot satisfy both old and new contracts.
- Inspect only: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/service/followup_service.py`
  - Responsibility: Async bridge around `FreeChatSession`. Do not duplicate this logic in the route.
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/analysis.py`, `analysis_submit.py`, `analysis_latest.py`, `cancel.py`, `events.py`, `sources.py`
  - Responsibility: Current uncommitted Web split. Confirm imports and route registration remain coherent after the follow-up fix.
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/static/webui/` and `D:/code/PA_Agent/PA_Agent-main/pa_agent/webui-frontend/`
  - Responsibility: Current Web UI source/build artifacts. Decide whether both should be committed, or whether one should be ignored/removed in a separate cleanup after confirmation.

---

### Task 1: Restore Follow-Up API Compatibility

**Files:**
- Modify: `D:/code/PA_Agent/PA_Agent-main/tests/unit/web/test_followup_api.py`
- Modify: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/server.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/web/test_followup_api.py`

- [ ] **Step 1: Write the failing compatibility test**

Add this test inside `class TestFollowupApi` in `D:/code/PA_Agent/PA_Agent-main/tests/unit/web/test_followup_api.py`:

```python
    def test_create_app_auto_wires_followup_service_from_analysis_session(self) -> None:
        """Lightweight app factory callers can still use follow-up chat."""
        mock_chat_session = MagicMock()
        mock_chat_session._turn = 0
        mock_chat_session.send.return_value = MagicMock(content="reply")

        svc = AnalysisService(orchestrator=None)
        svc._chat_session = mock_chat_session

        app = create_app(analysis_service=svc)
        client = TestClient(app)

        response = client.post(
            "/api/analysis/followup",
            json={"text": "why wait?"},
        )

        assert response.status_code == 200
        assert "event: followup_reply" in response.text
        data = _sse_data(response.text, "followup_reply")
        assert data is not None
        assert json.loads(data)["content"] == "reply"
```

- [ ] **Step 2: Run the new test and verify it fails before implementation**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web\test_followup_api.py::TestFollowupApi::test_create_app_auto_wires_followup_service_from_analysis_session -q
```

Expected: `FAILED` with status `503` or detail `Followup service not initialized`.

- [ ] **Step 3: Implement minimal app-factory wiring**

In `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/server.py`, replace:

```python
    app.state.followup_service = followup_service
```

with:

```python
    if followup_service is None and analysis_service is not None:
        followup_service = FollowupService(ledger=ledger, settings=settings)
        followup_service.set_chat_session(
            getattr(analysis_service, "_chat_session", None)
        )
    app.state.followup_service = followup_service
```

Important placement: `settings = getattr(data_service, "_settings", None)` must exist before this block. If the current file still defines `settings` after `app.state.followup_service`, move only the `settings = ...` assignment upward, immediately after `app.state.ledger = ledger`.

- [ ] **Step 4: Run the focused compatibility test**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web\test_followup_api.py::TestFollowupApi::test_create_app_auto_wires_followup_service_from_analysis_session -q
```

Expected: `1 passed`.

- [ ] **Step 5: Run the full follow-up API test file**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web\test_followup_api.py -q
```

Expected: all follow-up tests pass. If `test_followup_error_when_no_chat_session` expects `200` but the route now returns `400`, preserve the current route contract by keeping `FollowupService` initialized and letting `FollowupService.send()` emit the SSE `error` event for an empty session.

- [ ] **Step 6: Commit the compatibility fix**

Run from `D:/code/PA_Agent`:

```powershell
git add PA_Agent-main/pa_agent/web/server.py PA_Agent-main/tests/unit/web/test_followup_api.py
git commit -m "fix: restore followup api compatibility"
```

Expected: a local commit on `codex/integrate-upstream-0.992`. Do not push.

---

### Task 2: Validate Current Web API Split

**Files:**
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/analysis.py`
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/analysis_submit.py`
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/analysis_latest.py`
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/cancel.py`
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/events.py`
- Inspect/modify if tests require it: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/api/sources.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/web/`

- [ ] **Step 1: Run the Web unit tests**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web -q
```

Expected: either all pass, or failures are limited to files inside `tests/unit/web`.

- [ ] **Step 2: If route registration fails, inspect imports**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
python -m compileall pa_agent\web
```

Expected: `compileall` succeeds. If it reports an import or syntax error, fix the named file only.

- [ ] **Step 3: If `/api/analysis/latest` fails with 503, preserve fallback service creation**

Confirm this block exists in `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/server.py`:

```python
    app.state.analysis_latest_service = (
        analysis_latest_service
        if analysis_latest_service is not None
        else AnalysisLatestService(settings=settings, ledger=ledger)
    )
```

If missing, restore it exactly so lightweight tests do not need a full `AppContext`.

- [ ] **Step 4: If cancel tests fail because producer and consumer use different registries, preserve registry reuse**

Confirm this block exists in `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/server.py`:

```python
    if cancel_registry is None and analysis_service is not None:
        cancel_registry = getattr(analysis_service, "cancel_registry", None)
    app.state.cancel_registry = cancel_registry or default_registry()
```

If missing, restore it exactly so `AnalysisService` and the cancel router share the same run registry.

- [ ] **Step 5: Re-run Web unit tests**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web -q
```

Expected: Web unit tests pass. If failures remain outside follow-up/latest/cancel wiring, record the exact failing test names before editing.

- [ ] **Step 6: Commit coherent Web API split fixes**

Run from `D:/code/PA_Agent`:

```powershell
git add PA_Agent-main/pa_agent/web PA_Agent-main/tests/unit/web
git commit -m "refactor: stabilize web api service split"
```

Expected: one local commit containing only Web API/service/test changes. Do not include `webui-frontend`, `static/webui`, logs, data, caches, or copied project folders in this commit.

---

### Task 3: Decide and Contain Web UI Artifacts

**Files:**
- Inspect: `D:/code/PA_Agent/PA_Agent-main/pa_agent/web/static/webui/`
- Inspect: `D:/code/PA_Agent/PA_Agent-main/pa_agent/webui-frontend/`
- Inspect/modify: `D:/code/PA_Agent/.gitignore`
- Inspect/modify: `D:/code/PA_Agent/PA_Agent-main/.gitignore`

- [ ] **Step 1: List frontend artifact paths**

Run from `D:/code/PA_Agent`:

```powershell
git status --short -- PA_Agent-main/pa_agent/web/static/webui PA_Agent-main/pa_agent/webui-frontend
```

Expected: output shows exactly which frontend source/build files are untracked or modified.

- [ ] **Step 2: If `webui-frontend` is source and `static/webui` is build output, keep source tracked and ignore build output**

Add these lines to `D:/code/PA_Agent/PA_Agent-main/.gitignore` only if `static/webui` is generated by the frontend build:

```gitignore
# Web UI build output
pa_agent/web/static/webui/
```

Do not add the ignore rule if the running server depends on committed static files and no build step exists in deployment.

- [ ] **Step 3: If `static/webui` is the deployable UI and there is no reliable build step, commit static files and leave source untracked**

Use this staging shape from `D:/code/PA_Agent`:

```powershell
git add PA_Agent-main/pa_agent/web/static/webui
git status --short
```

Expected: only deployable static UI files are staged. Do not stage `PA_Agent-main/webui.log`, `PA_Agent-main/data/`, `PA_Agent-main/tmp_pytest/`, `.claude/`, or `PA_Agent-main - 副本/`.

- [ ] **Step 4: Run the local static-file smoke test**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
python -m compileall pa_agent\web
```

Expected: server-side code still compiles after artifact decision.

- [ ] **Step 5: Commit the Web UI artifact decision**

Run from `D:/code/PA_Agent`:

```powershell
git commit -m "chore: contain web ui artifacts"
```

Expected: one local commit containing either tracked UI artifacts or ignore rules, not both unless deliberately required by deployment.

---

### Task 4: Re-Run AI and Decision Regression Tests

**Files:**
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/ai/stage2_normalizer.py`
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/ai/trace_normalize.py`
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/ai/decision_nodes.py`
- Validate: `D:/code/PA_Agent/PA_Agent-main/pa_agent/orchestrator/two_stage.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/test_stage2_normalizer.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/test_decision_nodes_preflight.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/test_decision_nodes_judges.py`
- Test: `D:/code/PA_Agent/PA_Agent-main/tests/unit/test_decision_nodes_orchestrator.py`

- [ ] **Step 1: Run the stable AI/decision regression set**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\test_stage2_normalizer.py tests\unit\test_decision_nodes_preflight.py tests\unit\test_decision_nodes_judges.py tests\unit\test_decision_nodes_orchestrator.py -q
```

Expected: `88 passed`.

- [ ] **Step 2: Compile touched AI/orchestrator modules**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
python -m compileall pa_agent\ai\stage2_normalizer.py pa_agent\ai\trace_normalize.py pa_agent\ai\decision_nodes.py pa_agent\orchestrator\two_stage.py
```

Expected: compile succeeds with no syntax errors.

- [ ] **Step 3: If tests fail, stop and compare only files touched after commit `3958f192`**

Run from `D:/code/PA_Agent`:

```powershell
git diff 3958f192 -- PA_Agent-main/pa_agent/ai PA_Agent-main/pa_agent/orchestrator PA_Agent-main/tests/unit/test_stage2_normalizer.py PA_Agent-main/tests/unit/test_decision_nodes_preflight.py PA_Agent-main/tests/unit/test_decision_nodes_judges.py PA_Agent-main/tests/unit/test_decision_nodes_orchestrator.py
```

Expected: no diff unless a later task intentionally touched these files.

---

### Task 5: Full Verification and Known-Issue Classification

**Files:**
- Validate: `D:/code/PA_Agent/PA_Agent-main/tests/unit/`
- Validate: `D:/code/PA_Agent/PA_Agent-main/tests/integration/`
- Inspect dependencies if needed: `D:/code/PA_Agent/PA_Agent-main/pyproject.toml`

- [ ] **Step 1: Run Web plus AI target tests**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit\web tests\unit\test_stage2_normalizer.py tests\unit\test_decision_nodes_preflight.py tests\unit\test_decision_nodes_judges.py tests\unit\test_decision_nodes_orchestrator.py -q
```

Expected: all selected tests pass.

- [ ] **Step 2: Run the full unit suite to classify remaining failures**

Run from `D:/code/PA_Agent/PA_Agent-main`:

```powershell
pytest tests\unit -q
```

Expected: if the full suite still fails, failures should match known environment/dependency issues: missing `qtbot`/`pytest-qt`, missing `tvDatafeed`, or missing `jsonschema`.

- [ ] **Step 3: If `jsonschema not installed` still appears, decide dependency policy before editing tests**

Inspect `D:/code/PA_Agent/PA_Agent-main/pyproject.toml` for test dependencies:

```powershell
rg "jsonschema|pytest-qt|tvDatafeed" pyproject.toml requirements*.txt
```

Expected: if dependencies are absent, propose a separate dependency commit. Do not silently weaken schema tests.

- [ ] **Step 4: Record final verification result**

Create a short local note in the final response, not in code:

```text
Targeted tests: passed
Full unit suite: passed OR failed due known missing dependencies
Uncommitted files: listed by git status
Remote push: not performed
```

---

### Task 6: Prepare Merge Decision

**Files:**
- Inspect only: Git history and status under `D:/code/PA_Agent`

- [ ] **Step 1: Confirm branch and local commits**

Run from `D:/code/PA_Agent`:

```powershell
git branch --show-current
git log --oneline --decorate -5
```

Expected: current branch is `codex/integrate-upstream-0.992`, with local commits including `812853da`, `3958f192`, and the new Web commits.

- [ ] **Step 2: Confirm clean or intentionally dirty worktree**

Run from `D:/code/PA_Agent`:

```powershell
git status --short
```

Expected: no important unstaged source changes. Acceptable untracked local-only paths are `.claude/`, `PA_Agent-main/data/`, `PA_Agent-main/tmp_pytest/`, and logs if they are deliberately ignored or left untracked.

- [ ] **Step 3: Choose integration path**

Use this decision rule:

```text
If Web target tests pass and Web artifact decision is committed:
  merge branch back to main locally after user approval.
If Web remains unstable but AI/decision tests pass:
  cherry-pick only 812853da and 3958f192 onto main after user approval.
If AI/decision tests fail:
  do not merge; fix regression first.
```

- [ ] **Step 4: Do not push without explicit user approval**

Before any remote operation, ask the user for confirmation. The safe default is local-only commits and local-only merges.

---

## Self-Review

- Spec coverage: This plan covers the review result: committed AI/decision work, uncommitted Web split, follow-up API regression, Web UI artifact containment, test verification, and merge decision.
- Placeholder scan: No task uses deferred placeholders. Each code-changing task includes exact files, code snippets, commands, and expected outcomes.
- Type consistency: The plan uses existing `FollowupService`, `AnalysisService`, `create_app`, and `_chat_session` names exactly as present in the codebase.

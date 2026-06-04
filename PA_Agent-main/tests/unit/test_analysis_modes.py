"""Unit tests for selectable analysis process modes."""
from __future__ import annotations

from pathlib import Path

import pytest

from pa_agent.ai.prompt_assembler import PromptAssembler
from pa_agent.config.settings import Settings
from pa_agent.data.base import IndicatorBundle, KlineBar, KlineFrame
from pa_agent.gui.analysis_modes import (
    analysis_mode_choices,
    apply_analysis_mode,
    infer_analysis_mode_key,
)


def _make_frame(n: int = 5) -> KlineFrame:
    bars = tuple(
        KlineBar(
            seq=i + 1,
            ts_open=float(1_700_000_000 - i * 3600),
            open=2600.0 + i,
            high=2610.0 + i,
            low=2590.0 + i,
            close=2605.0 + i,
            volume=1000.0,
            closed=(i != 0),
        )
        for i in range(n)
    )
    indicators = IndicatorBundle(
        ema10=tuple(2600.0 + i for i in range(n)),
        ema20=tuple(2600.0 + i for i in range(n)),
        ema60=tuple(2600.0 + i for i in range(n)),
        atr14=tuple(5.0 for _ in range(n)),
    )
    return KlineFrame(
        symbol="XAUUSD",
        timeframe="1h",
        bars=bars,
        indicators=indicators,
        snapshot_ts_local_ms=1_700_000_000_000,
    )


def test_analysis_mode_choices_keep_original_first() -> None:
    """Toolbar analysis modes must preserve the legacy path as the first choice."""
    assert analysis_mode_choices() == [
        ("original", "原始分析过程"),
        ("optimized", "优化分析过程"),
    ]


def test_apply_analysis_mode_updates_general_settings() -> None:
    settings = Settings()

    mode = apply_analysis_mode(settings, "optimized")

    assert mode.key == "optimized"
    assert settings.general.analysis_mode == "optimized"
    assert infer_analysis_mode_key(settings) == "optimized"


def test_apply_analysis_mode_rejects_unknown_key() -> None:
    with pytest.raises(KeyError):
        apply_analysis_mode(Settings(), "unknown")


def test_stage2_optimized_uses_standalone_compact_messages() -> None:
    """Optimized Stage 2 should not resend Stage 1 user or assistant turns."""
    assembler = PromptAssembler(prompt_dir=Path("tests/fixtures/missing_prompts"))
    frame = _make_frame()
    stage1_messages = assembler.build_stage1(frame)
    stage1_user = stage1_messages[1]["content"]
    stage1_reply = '{"cycle_position":"spike","direction":"bearish","verbose":"FULL_STAGE1_REPLY"}'
    stage1_json = {
        "cycle_position": "spike",
        "direction": "bearish",
        "gate_result": "proceed",
        "gate_trace": [{"node_id": "0.1", "reason": "ok"}],
    }

    messages = assembler.build_stage2_optimized(
        frame=frame,
        stage1_messages=stage1_messages,
        stage1_reply_content=stage1_reply,
        stage1_json=stage1_json,
        strategy_files=[],
        experience_entries=[],
    )

    assert [m["role"] for m in messages] == ["system", "user"]
    combined = "\n".join(m["content"] for m in messages)
    assert stage1_user not in combined
    assert "FULL_STAGE1_REPLY" not in combined
    assert "优化分析过程" in combined
    assert "cycle_position" in combined

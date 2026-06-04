"""Tests for pattern routing overlays and stage-1 pattern coherence."""
from __future__ import annotations

from pa_agent.ai.coherence_checks import validate_stage1_coherence
from pa_agent.ai.pattern_routing import (
    merge_detected_patterns,
    validate_detected_patterns_vs_key_signals,
)
from pa_agent.ai.router import route_strategy_files


def test_merge_detected_patterns_from_entry_setup_wedge() -> None:
    s1 = {
        "cycle_position": "normal_channel",
        "direction": "bullish",
        "detected_patterns": [],
        "bar_analysis": {"entry_setup_type": "wedge"},
    }
    assert merge_detected_patterns(s1) == ["wedge"]


def test_route_loads_file14_when_entry_setup_wedge_only() -> None:
    s1 = {
        "cycle_position": "normal_channel",
        "direction": "bullish",
        "detected_patterns": [],
        "bar_analysis": {"entry_setup_type": "wedge"},
    }
    files = route_strategy_files(s1)
    assert "文件14-楔形形态分析交易.txt" in files


def test_route_loads_file18_on_breakout_pullback_entry_setup() -> None:
    s1 = {
        "cycle_position": "broad_channel",
        "direction": "bullish",
        "detected_patterns": [],
        "bar_analysis": {"entry_setup_type": "breakout_pullback"},
    }
    files = route_strategy_files(s1)
    assert "文件18-突破失败与突破测试.txt" in files


def test_trading_range_syncs_range_patterns_from_text() -> None:
    s1 = {
        "cycle_position": "trading_range",
        "direction": "neutral",
        "detected_patterns": [],
        "key_signals": ["K线重叠度高，多空力量均衡"],
        "risk_warning": "区间下沿若被突破，警惕假突破后快速收复",
        "bar_analysis": {"entry_setup_type": "none"},
    }
    from pa_agent.ai.stage1_normalizer import normalize_stage1

    out = normalize_stage1(s1, normalization_mode="strict")
    tags = set(out["detected_patterns"])
    assert "breakout_failure" in tags
    assert "middle_range" in tags or "overlap" in tags


def test_transition_role_mapped_to_structure() -> None:
    from pa_agent.ai.stage1_normalizer import normalize_stage1

    out = normalize_stage1(
        {
            "bar_by_bar_summary": [
                {"bar": "K1", "role": "transition", "bar_type": "inside", "reason": "x" * 8}
            ]
        },
        normalization_mode="strict",
    )
    assert out["bar_by_bar_summary"][0]["role"] == "structure"


def test_stage1_normalizer_trims_bar_by_bar_summary_to_recent_12() -> None:
    from pa_agent.ai.stage1_normalizer import normalize_stage1
    from tests.fixtures.gate_trace import make_bar_by_bar_summary

    out = normalize_stage1(
        {"bar_by_bar_summary": make_bar_by_bar_summary(22)},
        normalization_mode="strict",
    )

    assert len(out["bar_by_bar_summary"]) == 12
    assert [row["bar"] for row in out["bar_by_bar_summary"]] == [
        f"K{i}" for i in range(1, 13)
    ]


def test_stage1_validator_accepts_overlong_bar_by_bar_summary_after_trim() -> None:
    import json

    from pa_agent.ai.json_validator import JsonValidator, Ok
    from tests.fixtures.gate_trace import make_bar_by_bar_summary, make_mandatory_gate_trace_proceed

    raw = {
        "cycle_position": "broad_channel",
        "alternative_cycle_position": "trending_tr",
        "direction": "bullish",
        "diagnosis_confidence": 55,
        "spike_stage": None,
        "market_phase": "transitioning",
        "transition_risk": "medium",
        "detected_patterns": ["overlap", "middle_range"],
        "key_signals": ["K4-K1连续内包棒，波动率收缩"],
        "htf_context": "大周期上升后进入高位宽幅整理。",
        "entry_setup": "否",
        "strategy_files_needed": ["文件13-窄通道与宽通道策略.txt"],
        "risk_warning": "等待突破确认。",
        "bar_by_bar_summary": make_bar_by_bar_summary(22),
        "gate_trace": make_mandatory_gate_trace_proceed(
            cycle_branch="broad_channel",
            direction_branch="bullish",
            max_seq=22,
        ),
        "gate_result": "proceed",
    }

    result = JsonValidator().validate("stage1", json.dumps(raw, ensure_ascii=False))

    assert isinstance(result, Ok)
    assert len(result.obj["bar_by_bar_summary"]) == 12


def test_key_signals_wedge_without_detected_patterns_fails_coherence() -> None:
    s1 = {
        "gate_result": "wait",
        "gate_trace": [{"node_id": "1.2", "answer": "否", "bar_range": "K5-K1"}],
        "cycle_position": "unknown",
        "direction": "neutral",
        "key_signals": ["明显楔形三推结构"],
        "detected_patterns": [],
    }
    errs = validate_detected_patterns_vs_key_signals(s1)
    assert any("wedge" in e for e in errs)
    coherence = validate_stage1_coherence(s1, strict_bar_features=False)
    assert any("wedge" in e for e in coherence)


def test_tr_boundary_syncs_middle_range_and_barbwire() -> None:
    s1 = {
        "cycle_position": "trending_tr",
        "direction": "bullish",
        "detected_patterns": [],
        "key_signals": ["价格逼近区间下沿"],
        "bar_analysis": {"entry_setup_type": "tr_boundary"},
    }
    from pa_agent.ai.pattern_routing import sync_detected_patterns_field
    from pa_agent.ai.stage1_normalizer import normalize_stage1

    out = normalize_stage1(s1, normalization_mode="strict")
    tags = set(out["detected_patterns"])
    assert "middle_range" in tags
    assert "barbwire" in tags
    files = route_strategy_files(out)
    assert "文件21-铁丝网与无交易环境.txt" in files


def test_entry_setup_wedge_requires_detected_patterns_tag() -> None:
    s1 = {
        "key_signals": [],
        "detected_patterns": [],
        "bar_analysis": {"entry_setup_type": "wedge"},
    }
    errs = validate_detected_patterns_vs_key_signals(s1)
    assert any("entry_setup_type=wedge" in e for e in errs)

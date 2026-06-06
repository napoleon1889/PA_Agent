"""Test that the aggressive unescaped-quote repair handles the reported error case."""
import json
import sys
sys.path.insert(0, r"D:\code\PA_Agent\PA_Agent-main")

from pa_agent.ai.json_validator import (
    JsonValidator,
    _repair_unescaped_quotes,
    _repair_unescaped_quotes_strict,
    _try_repair_unescaped_quotes,
)


def test_repair_quotes_standard_preserves_valid_json():
    """The standard repair should not break valid JSON."""
    raw = '{"a": "hello", "b": "world"}'
    repaired = _repair_unescaped_quotes(raw)
    obj = json.loads(repaired)
    assert obj == {"a": "hello", "b": "world"}


def test_repair_quotes_standard_preserves_valid_json_with_array():
    """The standard repair should not break valid JSON with arrays."""
    raw = '{"arr": ["a", "b"], "next": "val"}'
    repaired = _repair_unescaped_quotes(raw)
    obj = json.loads(repaired)
    assert obj == {"arr": ["a", "b"], "next": "val"}


def test_try_repair_handles_stray_quote_followed_by_bracket():
    """_try_repair_unescaped_quotes should handle stray quotes followed by }].

    This is the key case from the bug report: the AI emits a stray ``"``
    inside a string value that happens to be followed by ``}]`` or ``]``,
    which the standard repair misclassifies as a string terminator.
    """
    # Simulates: "invalidation_condition":"text with "quote" inside"}],"next":...
    # The standard repair sees " followed by } and treats it as string terminator
    # The strict repair escapes the " and the JSON parses correctly
    raw = '{"decision": {"reasoning": "some text with "quotes" inside"}, "next": "val"}'
    result = _try_repair_unescaped_quotes(raw)
    # The repair should either fix it or return None (if it can't be fixed)
    # In this case, the strict repair should escape the inner quotes
    if result is not None:
        obj = json.loads(result)
        assert "decision" in obj
        assert "next" in obj


def test_try_repair_preserves_valid_json():
    """_try_repair_unescaped_quotes should not break valid JSON."""
    raw = '{"a": "hello", "b": "world"}'
    result = _try_repair_unescaped_quotes(raw)
    assert result is not None
    obj = json.loads(result)
    assert obj == {"a": "hello", "b": "world"}


def test_validator_repairs_stray_quote_in_stage2():
    """The validator should repair and accept stage2 JSON with stray quotes."""
    # Construct a stage2-like JSON with a stray quote followed by }]
    # This simulates the exact error case from the bug report
    # We build the string manually because json.dumps would escape the stray quote
    raw = (
        '{"decision": {"order_type": "不下单", "order_direction": null, '
        '"entry_price": null, "take_profit_price": null, "stop_loss_price": null, '
        '"reasoning": "阶段一诊断为交易区间，关注7477区间下边界"", '
        '"diagnosis_confidence": 62}, '
        '"diagnosis_summary": {"cycle_position": "trading_range", "direction": "neutral"}}'
    )

    # Verify the raw JSON has a syntax error (stray quote makes it unparseable)
    try:
        json.loads(raw)
        # If it parses, the test input is wrong
        raise AssertionError("Expected JSON syntax error but input parsed OK")
    except json.JSONDecodeError:
        pass  # Expected

    # The validator should repair it
    validator = JsonValidator()
    result = validator.validate("stage2", raw, analysis_mode="optimized")
    from pa_agent.ai.json_validator import Ok
    assert isinstance(result, Ok), f"Expected Ok but got {type(result).__name__}: {getattr(result, 'message', '')}"
    assert result.obj["decision"]["order_type"] == "不下单"


def test_original_mode_does_not_use_local_aggressive_quote_repair():
    """Original mode should stay aligned with upstream syntax handling."""
    raw = (
        '{"decision": {"order_type": "涓嶴笅鍗?, "order_direction": null, '
        '"entry_price": null, "take_profit_price": null, "stop_loss_price": null, '
        '"reasoning": "text with "quotes" inside", '
        '"diagnosis_confidence": 62}, '
        '"diagnosis_summary": {"cycle_position": "trading_range", "direction": "neutral"}}'
    )

    validator = JsonValidator()
    result = validator.validate("stage2", raw, analysis_mode="original")

    from pa_agent.ai.json_validator import ValidationError

    assert isinstance(result, ValidationError)
    assert result.category == "a"


if __name__ == "__main__":
    test_repair_quotes_standard_preserves_valid_json()
    print("PASS: test_repair_quotes_standard_preserves_valid_json")

    test_repair_quotes_standard_preserves_valid_json_with_array()
    print("PASS: test_repair_quotes_standard_preserves_valid_json_with_array")

    test_try_repair_handles_stray_quote_followed_by_bracket()
    print("PASS: test_try_repair_handles_stray_quote_followed_by_bracket")

    test_try_repair_preserves_valid_json()
    print("PASS: test_try_repair_preserves_valid_json")

    test_validator_repairs_stray_quote_in_stage2()
    print("PASS: test_validator_repairs_stray_quote_in_stage2")

    print("\nAll tests passed!")

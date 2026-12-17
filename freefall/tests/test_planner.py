import pytest

from freefall.planner import PlanParseError, build_system_prompt, build_user_text, extract_json, parse_plan


def test_extract_json_variants():
    assert extract_json('{"a": 1}') == {"a": 1}
    assert extract_json('```json\n{"a": 2}\n```') == {"a": 2}
    assert extract_json('Sure! Here it is: {"a": 3} hope that helps') == {"a": 3}
    with pytest.raises(PlanParseError):
        extract_json("no json here")


def test_parse_plan_keeps_valid_drops_invalid():
    plan = parse_plan('''{"intent": "open yt", "complete": "true", "confidence": 1.7,
        "actions": [{"type": "open_url", "url": "https://youtube.com"}, {"type": "fly"}],
        "done": false, "say": "ok"}''')
    assert plan.intent == "open yt"
    assert plan.complete is True
    assert plan.confidence == 1.0
    assert [a.type for a in plan.actions] == ["open_url"]
    assert plan.dropped and "fly" in plan.dropped[0]
    assert plan.done is False


def test_parse_plan_defaults():
    plan = parse_plan('{"actions": {"type": "wait", "seconds": 1}}')
    assert len(plan.actions) == 1 and plan.done and plan.confidence == 0.0


def test_prompts_mention_coordinate_space():
    assert "0 (left) to 1279" in build_system_prompt(1280, 720, "pixel")
    assert "0-1000" in build_system_prompt(1280, 720, "norm1000")
    text = build_user_text("open", final=False, history=["x"], step=0, max_steps=8)
    assert "PARTIAL" in text and "- x" in text

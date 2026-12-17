import pytest

from freefall.actions import ActionError, Risk, classify, normalize_keys, parse_action


def test_parse_click_coerces_numbers_and_defaults():
    a = parse_action({"type": "click", "x": "10", "y": 20.5})
    assert a.params == {"x": 10.0, "y": 20.5, "button": "left", "clicks": 1}
    assert a.describe() == "click (10, 20.5)"


@pytest.mark.parametrize("raw", [
    {"type": "click", "x": 1},
    {"type": "teleport"},
    {"type": "type", "text": ""},
    {"type": "click", "x": True, "y": 1},
    {"type": "open_url", "url": "file:///C:/Windows/system32"},
    {"type": "open_url", "url": "mailto:a@b.c"},
    {"type": "open_url", "url": "javascript:alert(1)"},
    "click",
])
def test_parse_rejects_bad_actions(raw):
    with pytest.raises(ActionError):
        parse_action(raw)


def test_open_url_adds_scheme():
    assert parse_action({"type": "open_url", "url": "youtube.com"}).params["url"] == "https://youtube.com"


def test_wait_is_clamped():
    assert parse_action({"type": "wait", "seconds": 999}).params["seconds"] == 10.0


def test_normalize_keys():
    assert normalize_keys("Control + Shift + T") == "ctrl+shift+t"
    assert normalize_keys("Return") == "enter"
    assert normalize_keys("shift+windows+s") == "shift+win+s"
    assert normalize_keys("F4+alt") == "alt+f4"


@pytest.mark.parametrize("raw,risk", [
    ({"type": "open_url", "url": "https://x.com"}, Risk.SAFE),
    ({"type": "launch_app", "name": "notepad"}, Risk.SAFE),
    ({"type": "scroll", "amount": -3}, Risk.SAFE),
    ({"type": "click", "x": 1, "y": 2}, Risk.NORMAL),
    ({"type": "type", "text": "hello"}, Risk.NORMAL),
    ({"type": "key", "keys": "ctrl+l"}, Risk.NORMAL),
    ({"type": "key", "keys": "alt+F4"}, Risk.DESTRUCTIVE),
    ({"type": "key", "keys": "shift+delete"}, Risk.DESTRUCTIVE),
    ({"type": "type", "text": "rm -rf ~/projects", "enter": True}, Risk.DESTRUCTIVE),
    ({"type": "type", "text": "Remove-Item C:\\data -Recurse"}, Risk.DESTRUCTIVE),
    ({"type": "click", "x": 1, "y": 2, "destructive": True}, Risk.DESTRUCTIVE),
])
def test_classify(raw, risk):
    assert classify(parse_action(raw)) == risk


def test_open_url_host_with_port():
    assert parse_action({"type": "open_url", "url": "localhost:8080"}).params["url"] == "https://localhost:8080"

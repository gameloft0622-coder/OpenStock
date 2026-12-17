from freefall.actions import parse_action
from freefall.config import SpeculationConfig
from freefall.planner import Plan
from freefall.speculator import Speculator, compatible, tokenize


def plan(*actions, complete=True, confidence=0.9, done=True):
    return Plan(intent="t", complete=complete, confidence=confidence,
                actions=[parse_action(a) for a in actions], done=done)


URL = {"type": "open_url", "url": "https://youtube.com"}
CLICK = {"type": "click", "x": 1, "y": 2}


def test_tokenize_handles_cjk_and_punctuation():
    assert tokenize("Open YouTube, please!") == ["open", "youtube", "please"]
    assert tokenize("打开记事本") == ["打", "开", "记", "事", "本"]


def test_compatible():
    a = tokenize("open youtube")
    assert compatible(a, tokenize("open youtube please"), 2, 0.9)
    assert not compatible(a, tokenize("open youtube and search for cats"), 2, 0.9)
    assert not compatible(a, tokenize("close youtube"), 2, 0.9)


def test_min_words_and_single_inflight():
    s = Speculator(SpeculationConfig(min_words=3))
    assert s.on_partial("open you") is None
    r1 = s.on_partial("open youtube now")
    assert r1 is not None
    assert s.on_partial("open youtube now and") is None  # one in flight
    s.on_result(r1, plan(URL), None, 0)
    r2 = s.take_pending()
    assert r2 is not None and r2.text == "open youtube now and"


def test_only_safe_prefix_runs_speculatively():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    run = s.on_result(r, plan(URL, CLICK, URL), None, 0)
    assert [a.type for a in run] == ["open_url"]


def test_low_confidence_runs_nothing():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    assert s.on_result(r, plan(URL, confidence=0.3), None, 0) == []


def test_destructive_never_speculative():
    s = Speculator(SpeculationConfig(min_words=1, speculative_actions=["open_url", "key"]))
    r = s.on_partial("close it")
    assert s.on_result(r, plan({"type": "key", "keys": "alt+f4"}), None, 0) == []


def test_commit_when_final_matches_and_screen_unchanged():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    s.on_result(r, plan(URL, CLICK), "shot", 5)
    s.mark_executed(r, ["open_url https://youtube.com"], 6)
    d = s.on_final("open youtube please", 6)
    assert d.kind == "commit" and d.start == 1 and d.spec.shot == "shot"
    assert d.speculative_done == ["(while the user was speaking) open_url https://youtube.com"]


def test_replan_when_screen_changed_elsewhere():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    s.on_result(r, plan(URL, CLICK), None, 5)
    assert s.on_final("open youtube", 7).kind == "replan"


def test_replan_when_plan_incomplete_or_text_differs():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube and")
    s.on_result(r, plan(URL, complete=False), None, 0)
    assert s.on_final("open youtube and", 0).kind == "replan"
    s.reset()
    r = s.on_partial("open youtube")
    s.on_result(r, plan(URL), None, 0)
    assert s.on_final("open youtube and search for cats", 0).kind == "replan"


def test_stale_results_are_discarded():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    s.reset()
    assert s.on_result(r, plan(URL), None, 0) == []
    assert s.best is None


def test_result_discarded_when_user_said_something_else():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    s.on_partial("close the browser window")  # queued as pending; updates latest words
    assert s.on_result(r, plan(URL), None, 0) == []


def test_frozen_stores_plan_but_runs_nothing():
    s = Speculator(SpeculationConfig(min_words=1))
    r = s.on_partial("open youtube")
    s.freeze()
    assert s.on_result(r, plan(URL), None, 0) == []
    assert s.on_final("open youtube", 0).kind == "commit"


def test_repeated_leading_action_is_not_run_twice():
    s = Speculator(SpeculationConfig(min_words=1))
    r1 = s.on_partial("open youtube")
    assert [a.type for a in s.on_result(r1, plan(URL, complete=False), None, 0)] == ["open_url"]
    s.mark_executed(r1, ["open_url https://youtube.com"], 1)
    r2 = s.on_partial("open youtube and scroll")
    run = s.on_result(r2, plan(URL, {"type": "scroll", "amount": -2}, CLICK), "shot2", 1)
    assert [a.type for a in run] == ["scroll"]
    s.mark_executed(r2, ["scroll -2"], 2)
    d = s.on_final("open youtube and scroll", 2)
    assert d.kind == "commit" and d.start == 2  # url skipped + scroll ran; click remains

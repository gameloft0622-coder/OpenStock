import threading

from freefall.agent import Agent, is_stop_command, is_yes
from freefall.executor import Executor
from freefall.speculator import Speculator

from conftest import FakeCapturer, FakeProvider, RecordingBackend, wait_for

URL = "https://www.youtube.com/results?search_query=lofi"


def build(cfg, responder, delay_s=0.0):
    provider = FakeProvider(responder, delay_s)
    backend = RecordingBackend()
    executor = Executor(backend, "pixel", confirm=lambda d: False,
                        speculative_types=set(cfg.speculation.speculative_actions), action_delay_s=0)
    agent = Agent(cfg, provider, FakeCapturer(), executor, Speculator(cfg.speculation))
    threading.Thread(target=agent.run, daemon=True).start()
    return agent, provider, backend


def finish(agent):
    assert agent.idle.wait(5), "agent did not finish"
    agent.stop()


def test_acts_before_final_and_commits_without_new_model_call(fast_config):
    def responder(text, final, user):
        return {"intent": "lofi on youtube", "complete": True, "confidence": 0.95, "done": True,
                "actions": [{"type": "open_url", "url": URL}, {"type": "click", "x": 100, "y": 50}]}

    agent, provider, backend = build(fast_config, responder)
    agent.partial("play lofi on youtube")
    assert wait_for(lambda: ("open_url", URL) in backend.calls), "speculative open_url never ran"
    agent.final("play lofi on youtube please")
    finish(agent)
    # the click maps 1000x500 model space onto the 2000x1000 screen
    assert backend.calls == [("open_url", URL), ("click", 200, 100, "left", 1)]
    assert len(provider.calls) == 1  # only the speculative call; commit reused it


def test_replans_from_current_state_when_request_grows(fast_config):
    def responder(text, final, user):
        if not final:
            return {"intent": "youtube", "complete": False, "confidence": 0.9, "done": False,
                    "actions": [{"type": "open_url", "url": "https://www.youtube.com"}]}
        return {"intent": "search", "complete": True, "confidence": 1, "done": True,
                "actions": [{"type": "type", "text": "cats", "enter": True}]}

    agent, provider, backend = build(fast_config, responder)
    agent.partial("open youtube and")
    assert wait_for(lambda: len(backend.calls) == 1)
    agent.final("open youtube and search for cats")
    finish(agent)
    assert backend.calls == [("open_url", "https://www.youtube.com"), ("type", "cats", True)]
    final_prompt = provider.calls[-1]
    assert "FINAL" in final_prompt
    assert "(while the user was speaking) open_url https://www.youtube.com" in final_prompt


def test_multi_step_loop(fast_config):
    def responder(text, final, user):
        step = user.count("- step")
        if step == 0:
            return {"intent": "s1", "done": False, "actions": [{"type": "launch_app", "name": "notepad"}]}
        return {"intent": "s2", "done": True, "actions": [{"type": "type", "text": "hello"}]}

    fast_config.speculation.enabled = False
    agent, provider, backend = build(fast_config, responder)
    agent.final("open notepad and write hello")
    finish(agent)
    assert backend.calls == [("launch_app", "notepad"), ("type", "hello", False)]
    assert len(provider.calls) == 2


def _destructive(text, final, user):
    return {"intent": "close", "done": True, "actions": [{"type": "key", "keys": "alt+f4"}]}


def test_destructive_runs_after_spoken_yes(fast_config):
    fast_config.speculation.enabled = False
    agent, _, backend = build(fast_config, _destructive)
    agent.final("close this window")
    assert wait_for(lambda: agent.confirm_q is not None)
    agent.final("yes do it")
    finish(agent)
    assert backend.calls == [("hotkey", ("alt", "f4"))]


def test_destructive_skipped_on_no(fast_config):
    fast_config.speculation.enabled = False
    agent, _, backend = build(fast_config, _destructive)
    agent.final("close this window")
    assert wait_for(lambda: agent.confirm_q is not None)
    agent.final("no")
    finish(agent)
    assert backend.calls == []


def test_kill_cancels_multi_step_task(fast_config):
    fast_config.speculation.enabled = False

    def responder(text, final, user):
        return {"intent": "scroll forever", "done": False, "actions": [{"type": "scroll", "amount": -1}]}

    agent, _, backend = build(fast_config, responder, delay_s=0.05)
    agent.final("keep scrolling")
    assert wait_for(lambda: len(backend.calls) >= 1)
    agent.kill()
    finish(agent)
    assert len(backend.calls) < fast_config.safety.max_steps


def test_voice_helpers():
    assert is_yes("Yes, go ahead.") and is_yes("好的")
    assert not is_yes("no, don't") and not is_yes("")
    assert is_stop_command("Stop!") and is_stop_command("never mind") and is_stop_command("取消")
    assert not is_stop_command("stop the music in spotify please now")


def test_speculation_does_not_repeat_actions(fast_config):
    def responder(text, final, user):
        return {"intent": "scroll", "complete": True, "confidence": 0.95, "done": True,
                "actions": [{"type": "scroll", "amount": -3}, {"type": "click", "x": 10, "y": 10}]}

    agent, provider, backend = build(fast_config, responder)
    for words in ("scroll down the", "scroll down the page", "scroll down the page now"):
        agent.partial(words)
    assert wait_for(lambda: len(provider.calls) >= 2)
    agent.final("scroll down the page now")
    finish(agent)
    assert [c[0] for c in backend.calls] == ["scroll", "click"]

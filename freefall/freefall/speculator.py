"""Speculative execution: plan (and start acting) on partial transcripts.

While you talk, each new partial transcript can launch a planning call (one in flight at a
time). When a plan comes back confident, its leading *safe* actions (open a URL, launch an
app, scroll...) run immediately, so slow things like page loads overlap with your speech.
When the final transcript arrives:

* commit: it matches the speculated text (at most a couple of extra words), the plan judged
  the request complete, and nothing touched the screen since that plan's screenshot except
  the plan's own speculative prefix. The rest of that plan runs with no new model call.
* replan: anything else. The planner gets a fresh screenshot plus the list of actions that
  already ran speculatively, so it continues from (or corrects) the current state.

This module is pure logic, safe to call from several threads.
"""

from __future__ import annotations

import re
import threading
from dataclasses import dataclass, field
from difflib import SequenceMatcher
from typing import Any

from .actions import Action, Risk, classify
from .config import SpeculationConfig
from .planner import Plan

_TOKEN = re.compile(
    r"[\u3040-\u30ff\u3400-\u4dbf\u4e00-\u9fff\uac00-\ud7af]|[^\W_]+(?:'[^\W_]+)?",
    re.UNICODE,
)


def tokenize(text: str) -> list[str]:
    """Lower-cased words; CJK characters count individually."""
    return [t.lower() for t in _TOKEN.findall(text)]


def compatible(spec: list[str], final: list[str], max_extra: int, min_ratio: float) -> bool:
    """Does the final transcript still mean what the speculated partial meant?"""
    if not spec or not final:
        return False
    extra = len(final) - len(spec)
    if abs(extra) > max_extra:
        return False
    if extra >= 0 and final[: len(spec)] == spec:
        return True
    return SequenceMatcher(None, spec, final).ratio() >= min_ratio


def still_relevant(spec: list[str], latest: list[str]) -> bool:
    """Is the speculated partial still a (fuzzy) prefix of what the user has said so far?"""
    if not latest:
        return True
    head = latest[: len(spec)]
    return head == spec or SequenceMatcher(None, spec, head).ratio() >= 0.8


@dataclass(frozen=True)
class SpecRequest:
    utterance: int
    gen: int
    text: str


@dataclass
class SpecPlan:
    req: SpecRequest
    plan: Plan
    shot: Any
    screen_version: int  # executor version when the screenshot was taken
    executed: int = 0  # how many leading plan.actions are already done
    version_after: int = 0  # executor version once that prefix is done


@dataclass
class FinalDecision:
    kind: str  # "commit" | "replan"
    spec: SpecPlan | None = None
    start: int = 0  # index into spec.plan.actions to resume from
    speculative_done: list[str] = field(default_factory=list)


class Speculator:
    def __init__(self, cfg: SpeculationConfig):
        self.cfg = cfg
        self._lock = threading.Lock()
        self.utterance = 0
        self.gen = 0
        self.reset()

    def reset(self) -> None:
        """Start a new utterance; results for older ones are discarded."""
        with self._lock:
            self.utterance += 1
            self.inflight: SpecRequest | None = None
            self.pending: str | None = None
            self.latest: list[str] = []
            self.last_launched: list[str] | None = None
            self.best: SpecPlan | None = None
            self.done: list[str] = []  # speculative actions that ran (for the planner's history)
            self.scheduled: set[str] = set()  # handed out to run; used to avoid repeats
            self.frozen = False

    def freeze(self) -> None:
        """The final transcript arrived: launch nothing new and run nothing more speculatively."""
        with self._lock:
            self.frozen = True

    def speculative_history(self) -> list[str]:
        with self._lock:
            return [f"(while the user was speaking) {d}" for d in self.done]

    def on_partial(self, text: str) -> SpecRequest | None:
        toks = tokenize(text)
        with self._lock:
            if not self.cfg.enabled or self.frozen:
                return None
            self.latest = toks
            if len(toks) < self.cfg.min_words or toks == self.last_launched:
                return None
            if self.inflight is not None:
                self.pending = text  # launch after the current call returns
                return None
            self.gen += 1
            req = SpecRequest(self.utterance, self.gen, text)
            self.inflight = req
            self.last_launched = toks
            self.pending = None
            return req

    def take_pending(self) -> SpecRequest | None:
        with self._lock:
            text, self.pending = self.pending, None
        return self.on_partial(text) if text else None

    def on_error(self, req: SpecRequest) -> None:
        with self._lock:
            if self.inflight == req:
                self.inflight = None

    def on_result(self, req: SpecRequest, plan: Plan, shot: Any, screen_version: int) -> list[Action]:
        """Store the plan; return the actions that may run right now."""
        with self._lock:
            if req.utterance != self.utterance:
                return []
            if self.inflight == req:
                self.inflight = None
            if not still_relevant(tokenize(req.text), self.latest):
                return []  # the user has since said something else
            # Leading actions an earlier speculation already ran (the same URL, the same
            # app) count as done rather than running twice.
            skip = 0
            while skip < len(plan.actions) and plan.actions[skip].describe() in self.scheduled:
                skip += 1
            self.best = SpecPlan(req, plan, shot, screen_version, skip, screen_version)
            if self.frozen or plan.confidence < self.cfg.min_confidence:
                return []
            allowed = set(self.cfg.speculative_actions)
            run: list[Action] = []
            for action in plan.actions[skip:]:
                if action.type not in allowed or classify(action) >= Risk.DESTRUCTIVE:
                    break
                run.append(action)
            self.scheduled.update(a.describe() for a in run)
            return run

    def mark_executed(self, req: SpecRequest, descriptions: list[str], version_after: int) -> None:
        with self._lock:
            if req.utterance != self.utterance:
                return
            self.done.extend(descriptions)
            if self.best is not None and self.best.req == req:
                self.best.executed += len(descriptions)
                self.best.version_after = version_after

    def on_final(self, text: str, screen_version: int) -> FinalDecision:
        final = tokenize(text)
        with self._lock:
            self.frozen = True
            done = [f"(while the user was speaking) {d}" for d in self.done]
            best = self.best
            if best is not None and best.plan.complete:
                if best.version_after == screen_version and compatible(
                    tokenize(best.req.text),
                    final,
                    self.cfg.commit_max_extra_words,
                    self.cfg.commit_similarity,
                ):
                    return FinalDecision("commit", best, best.executed, done)
            return FinalDecision("replan", None, 0, done)

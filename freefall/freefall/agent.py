"""Orchestrator: routes transcripts to speculation, tasks, confirmations and the kill switch.

Threads:
  main loop   consumes events (partial/final transcripts, speculation results, kill...)
  spec worker screenshot + planning calls for partial transcripts (one at a time)
  task worker every action, speculative or not, runs here in FIFO order
"""

from __future__ import annotations

import logging
import queue
import threading
import time
from concurrent.futures import ThreadPoolExecutor
from typing import Protocol

from .config import Config
from .executor import Executor
from .planner import make_plan
from .providers.base import Provider
from .screen import Screenshot, SizeFn
from .speculator import SpecRequest, Speculator, tokenize

log = logging.getLogger("freefall")

YES = {"yes", "yeah", "yep", "yup", "sure", "ok", "okay", "confirm", "confirmed", "proceed",
       "go", "do", "是", "好", "对", "确", "可", "行"}
NO = {"no", "nope", "don't", "dont", "cancel", "stop", "abort", "不", "别", "取", "停"}
STOP_WORDS = {"stop", "cancel", "abort", "nevermind", "停", "取"}


def is_yes(text: str) -> bool:
    toks = set(tokenize(text))
    return bool(toks & YES) and not (toks & NO)


def is_stop_command(text: str) -> bool:
    toks = tokenize(text)
    joined = " ".join(toks)
    return len(toks) <= 3 and (bool(set(toks) & STOP_WORDS) or "never mind" in joined)


class Capturer(Protocol):
    def capture(self, size_fn: SizeFn) -> Screenshot: ...


class Agent:
    def __init__(
        self,
        cfg: Config,
        provider: Provider,
        capturer: Capturer,
        executor: Executor,
        speculator: Speculator,
    ):
        self.cfg = cfg
        self.provider = provider
        self.capturer = capturer
        self.executor = executor
        self.spec = speculator
        executor.confirm = self.confirm
        self.events: queue.Queue = queue.Queue()
        self.spec_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="spec")
        self.task_pool = ThreadPoolExecutor(max_workers=1, thread_name_prefix="task")
        self.busy = False
        self.task_cancels: set[threading.Event] = set()
        self.spec_cancel = threading.Event()
        self.confirm_q: queue.Queue | None = None
        self.idle = threading.Event()
        self.idle.set()
        self._stop = threading.Event()
        self._pending_tasks = 0

    # ---- producers (any thread) -------------------------------------------------
    def partial(self, text: str) -> None:
        self.events.put(("partial", text))

    def final(self, text: str) -> None:
        self.idle.clear()
        self.events.put(("final", text))

    def kill(self) -> None:
        self.events.put(("kill", None))

    def stop(self) -> None:
        self._stop.set()
        self.events.put(("stop", None))

    # ---- main loop ----------------------------------------------------------------
    def run(self) -> None:
        while not self._stop.is_set():
            kind, payload = self.events.get()
            try:
                getattr(self, f"_on_{kind}")(payload)
            except Exception:
                log.exception("error handling %s", kind)
        self._cancel_tasks()
        self.spec_cancel.set()
        self.spec_pool.shutdown(wait=False, cancel_futures=True)
        self.task_pool.shutdown(wait=False, cancel_futures=True)

    def _on_stop(self, _):
        pass

    def _on_partial(self, text: str) -> None:
        if self.busy or self.confirm_q is not None:
            return
        req = self.spec.on_partial(text)
        if req is not None:
            self.spec_pool.submit(self._speculate, req)

    def _on_spec_result(self, payload) -> None:
        req, plan, shot, version = payload
        if plan is None:
            self.spec.on_error(req)
        else:
            actions = self.spec.on_result(req, plan, shot, version)
            if actions and not self.busy:
                # The next speculation waits until these ran, so its screenshot shows them.
                self.task_pool.submit(self._run_speculative, req, actions, shot, self.spec_cancel)
                return
        self._launch_pending()

    def _on_spec_ran(self, _) -> None:
        self._launch_pending()

    def _launch_pending(self) -> None:
        if self.busy:
            return
        nxt = self.spec.take_pending()
        if nxt is not None:
            self.spec_pool.submit(self._speculate, nxt)

    def _on_final(self, text: str) -> None:
        if self.confirm_q is not None:
            self.confirm_q.put(text)
            return
        log.info("[heard] %s", text)
        if is_stop_command(text):
            log.info("[stop] cancelling")
            self._cancel_everything()
            self._maybe_idle()
            return
        if self.busy:
            log.info("[barge-in] new request, cancelling the current one")
            self._cancel_tasks()
        self.spec.freeze()
        self.busy = True
        self._pending_tasks += 1
        cancel = threading.Event()
        self.task_cancels.add(cancel)
        self.task_pool.submit(self._run_task, text, cancel)

    def _on_task_done(self, cancel: threading.Event) -> None:
        self.task_cancels.discard(cancel)
        self._pending_tasks -= 1
        if self._pending_tasks == 0:
            self.busy = False
        self._maybe_idle()

    def _on_kill(self, _) -> None:
        log.warning("[kill] stopping all actions")
        self._cancel_everything()
        if self.confirm_q is not None:
            self.confirm_q.put("no")
        self._maybe_idle()

    def _cancel_tasks(self) -> None:
        for ev in self.task_cancels:
            ev.set()

    def _cancel_everything(self) -> None:
        self._cancel_tasks()
        self.spec_cancel.set()
        self.spec_cancel = threading.Event()
        self.spec.reset()

    def _maybe_idle(self) -> None:
        if self._pending_tasks == 0 and self.events.empty():
            self.idle.set()

    # ---- workers ------------------------------------------------------------------
    def _speculate(self, req: SpecRequest) -> None:
        plan = shot = None
        version = self.executor.screen_version
        try:
            shot = self.capturer.capture(self.provider.image_size)
            plan = make_plan(
                self.provider,
                req.text,
                shot,
                final=False,
                history=self.spec.speculative_history(),
                max_steps=self.cfg.safety.max_steps,
            )
            log.debug("[spec-plan] %r -> %s (conf %.2f)", req.text, plan.intent, plan.confidence)
        except Exception as exc:
            log.warning("[spec] planning failed: %s", exc)
            plan = None
        self.events.put(("spec_result", (req, plan, shot, version)))

    def _run_speculative(self, req: SpecRequest, actions, shot, cancel: threading.Event) -> None:
        try:
            if not cancel.is_set():
                result = self.executor.run(actions, shot, cancel, speculative=True)
                self.spec.mark_executed(req, result.executed, self.executor.screen_version)
        finally:
            self.events.put(("spec_ran", req))

    def _run_task(self, text: str, cancel: threading.Event) -> None:
        try:
            if not cancel.is_set():
                self._task(text, cancel)
        except Exception as exc:
            log.error("[error] %s", exc)
        finally:
            self.events.put(("task_done", cancel))

    def _task(self, text: str, cancel: threading.Event) -> None:
        safety = self.cfg.safety
        max_steps = 1 if safety.dry_run else safety.max_steps
        decision = self.spec.on_final(text, self.executor.screen_version)
        self.spec.reset()
        history = list(decision.speculative_done)
        step = 0

        if decision.kind == "commit":
            sp = decision.spec
            remaining = sp.plan.actions[decision.start :]
            log.info("[commit] reusing speculative plan: %s (%d more actions)", sp.plan.intent, len(remaining))
            if sp.plan.say:
                log.info("[say] %s", sp.plan.say)
            result = self.executor.run(remaining, sp.shot, cancel)
            if result.executed:
                history.append("step 1: " + "; ".join(result.executed))
            if not result.ok:
                self._report_stop(result.stopped)
                return
            if sp.plan.done:
                log.info("[done] %s", sp.plan.intent)
                return
            step = 1

        while step < max_steps and not cancel.is_set():
            if step > 0 or decision.speculative_done:
                time.sleep(safety.settle_s)
            shot = self.capturer.capture(self.provider.image_size)
            plan = make_plan(
                self.provider, text, shot, final=True, history=history, step=step, max_steps=max_steps
            )
            if cancel.is_set():
                break
            log.info("[plan] %s", plan.intent or "(no intent)")
            for msg in plan.dropped:
                log.warning("  dropped invalid action: %s", msg)
            if plan.say:
                log.info("[say] %s", plan.say)
            result = self.executor.run(plan.actions, shot, cancel)
            if result.executed:
                history.append(f"step {step + 1}: " + "; ".join(result.executed))
            if not result.ok:
                self._report_stop(result.stopped)
                return
            if plan.done:
                log.info("[done] %s", plan.intent)
                return
            if not plan.actions:
                log.info("[stuck] the model returned no actions and is not done")
                return
            step += 1
        if cancel.is_set():
            log.info("[cancelled]")
        elif step >= max_steps:
            log.info("[limit] stopped after %d steps", max_steps)

    def _report_stop(self, reason: str) -> None:
        if reason == "declined":
            log.info("[declined] not running that action")
        elif reason == "cancelled":
            log.info("[cancelled]")
        elif reason == "failsafe":
            log.warning("[failsafe] mouse hit a screen corner; stopped")
        else:
            log.error("[error] %s", reason)

    # ---- confirmation (called from the task worker) -------------------------------
    def confirm(self, description: str) -> bool:
        q: queue.Queue = queue.Queue()
        self.confirm_q = q
        log.warning("[confirm] %s -- say 'yes' to run it, anything else to skip", description)
        try:
            answer = q.get(timeout=self.cfg.safety.confirm_timeout_s)
        except queue.Empty:
            answer = ""
        finally:
            self.confirm_q = None
        ok = is_yes(answer)
        log.info("[confirm] %s", "yes" if ok else "no")
        return ok

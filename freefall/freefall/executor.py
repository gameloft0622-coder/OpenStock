"""Runs actions against the OS (or a dry-run / test backend)."""

from __future__ import annotations

import logging
import subprocess
import sys
import threading
import time
import webbrowser
from dataclasses import dataclass, field
from typing import Callable, Protocol

from .actions import Action, Risk, classify
from .screen import Screenshot

log = logging.getLogger("freefall")


class InputBackend(Protocol):
    def click(self, x: int, y: int, button: str, clicks: int) -> None: ...
    def move(self, x: int, y: int) -> None: ...
    def drag(self, x: int, y: int, to_x: int, to_y: int) -> None: ...
    def scroll(self, notches: float, x: int | None, y: int | None) -> None: ...
    def type_text(self, text: str, enter: bool) -> None: ...
    def hotkey(self, keys: list[str]) -> None: ...
    def launch_app(self, name: str) -> None: ...
    def open_url(self, url: str) -> None: ...


class PyAutoGuiBackend:
    """Real mouse/keyboard. Slam the mouse into a screen corner to abort (pyautogui failsafe)."""

    def __init__(self) -> None:
        import pyautogui

        pyautogui.FAILSAFE = True
        pyautogui.PAUSE = 0.05
        self.pg = pyautogui

    def click(self, x, y, button, clicks):
        self.pg.click(x, y, clicks=clicks, interval=0.08, button=button)

    def move(self, x, y):
        self.pg.moveTo(x, y, duration=0.1)

    def drag(self, x, y, to_x, to_y):
        self.pg.moveTo(x, y, duration=0.1)
        self.pg.dragTo(to_x, to_y, duration=0.4, button="left")

    def scroll(self, notches, x, y):
        # Windows wheel events are in 1/120ths of a notch; other platforms take notches.
        units = int(round(notches * (120 if sys.platform == "win32" else 1)))
        if x is not None and y is not None:
            self.pg.scroll(units, x=x, y=y)
        else:
            self.pg.scroll(units)

    def type_text(self, text, enter):
        if text.isascii():
            self.pg.write(text, interval=0.008)
        else:
            self._paste(text)  # pyautogui cannot type non-ASCII (e.g. Chinese)
        if enter:
            self.pg.press("enter")

    def _paste(self, text):
        import pyperclip

        try:
            saved = pyperclip.paste()
        except Exception:
            saved = None
        pyperclip.copy(text)
        self.pg.hotkey("command" if sys.platform == "darwin" else "ctrl", "v")
        time.sleep(0.15)
        if saved is not None:
            pyperclip.copy(saved)

    def hotkey(self, keys):
        mapped = [{"win": "command" if sys.platform == "darwin" else "win"}.get(k, k) for k in keys]
        if len(mapped) == 1:
            self.pg.press(mapped[0])
        else:
            self.pg.hotkey(*mapped)

    def launch_app(self, name):
        if sys.platform == "win32":
            # Start-menu search: finds installed apps, Store apps and settings pages by name.
            self.pg.press("win")
            time.sleep(0.5)
            self.type_text(name, enter=False)
            time.sleep(0.7)
            self.pg.press("enter")
        elif sys.platform == "darwin":
            subprocess.Popen(["open", "-a", name])
        else:
            subprocess.Popen([name], start_new_session=True)

    def open_url(self, url):
        webbrowser.open(url, new=2)


class LogBackend:
    """Dry run: log what would happen, touch nothing."""

    def __getattr__(self, name):
        def record(*args, **kwargs):
            log.info("  [dry-run] %s %s", name, ", ".join(map(repr, args)))

        return record


@dataclass
class RunResult:
    executed: list[str] = field(default_factory=list)
    stopped: str = ""  # "" | cancelled | declined | not-speculative | failsafe | error: ...

    @property
    def ok(self) -> bool:
        return not self.stopped


class Executor:
    def __init__(
        self,
        backend: InputBackend,
        coordinate_space: str,
        *,
        confirm: Callable[[str], bool],
        confirm_destructive: bool = True,
        speculative_types: set[str] | None = None,
        action_delay_s: float = 0.15,
    ):
        self.backend = backend
        self.space = coordinate_space
        self.confirm = confirm
        self.confirm_destructive = confirm_destructive
        self.speculative_types = speculative_types or set()
        self.action_delay_s = action_delay_s
        self.screen_version = 0  # bumped by every executed action
        self._lock = threading.Lock()

    def run(
        self,
        actions: list[Action],
        shot: Screenshot | None,
        cancel: threading.Event | None = None,
        *,
        speculative: bool = False,
    ) -> RunResult:
        result = RunResult()
        with self._lock:
            for action in actions:
                if cancel is not None and cancel.is_set():
                    result.stopped = "cancelled"
                    break
                risk = classify(action)
                if speculative and (action.type not in self.speculative_types or risk >= Risk.DESTRUCTIVE):
                    result.stopped = "not-speculative"
                    break
                if risk >= Risk.DESTRUCTIVE and self.confirm_destructive:
                    if not self.confirm(action.describe()):
                        result.stopped = "declined"
                        break
                log.info("  %s %s", "[spec]" if speculative else "[act] ", action.describe())
                try:
                    self._do(action, shot)
                except Exception as exc:  # pyautogui.FailSafeException included
                    name = type(exc).__name__
                    result.stopped = "failsafe" if name == "FailSafeException" else f"error: {name}: {exc}"
                    break
                self.screen_version += 1
                result.executed.append(action.describe())
                if action.type != "wait":
                    time.sleep(self.action_delay_s)
        return result

    def _xy(self, shot: Screenshot | None, x: float, y: float) -> tuple[int, int]:
        if shot is None:
            raise ValueError("coordinate action without a screenshot")
        return shot.to_screen(x, y, self.space)

    def _do(self, a: Action, shot: Screenshot | None) -> None:
        p = a.params
        b = self.backend
        if a.type == "click":
            b.click(*self._xy(shot, p["x"], p["y"]), p["button"], p["clicks"])
        elif a.type == "double_click":
            b.click(*self._xy(shot, p["x"], p["y"]), "left", 2)
        elif a.type == "right_click":
            b.click(*self._xy(shot, p["x"], p["y"]), "right", 1)
        elif a.type == "move":
            b.move(*self._xy(shot, p["x"], p["y"]))
        elif a.type == "drag":
            b.drag(*self._xy(shot, p["x"], p["y"]), *self._xy(shot, p["to_x"], p["to_y"]))
        elif a.type == "scroll":
            if "x" in p:
                b.scroll(p["amount"], *self._xy(shot, p["x"], p["y"]))
            else:
                b.scroll(p["amount"], None, None)
        elif a.type == "type":
            b.type_text(p["text"], p["enter"])
        elif a.type == "key":
            b.hotkey(p["keys"].split("+"))
        elif a.type == "launch_app":
            b.launch_app(p["name"])
        elif a.type == "open_url":
            b.open_url(p["url"])
        elif a.type == "wait":
            time.sleep(p["seconds"])
        else:  # parse_action guarantees this is unreachable
            raise ValueError(f"unhandled action {a.type}")

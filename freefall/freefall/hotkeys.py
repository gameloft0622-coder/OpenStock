"""Global hotkeys: kill switch and mic mute."""

from __future__ import annotations

import logging
from typing import Callable

log = logging.getLogger("freefall")


def start_hotkeys(bindings: dict[str, Callable[[], None]]):
    bindings = {k: v for k, v in bindings.items() if k}
    if not bindings:
        return None
    try:
        from pynput import keyboard
    except Exception as exc:  # no desktop session, or pynput missing
        log.warning("[hotkeys] unavailable (%s); kill switch disabled", exc)
        return None
    listener = keyboard.GlobalHotKeys(bindings)
    listener.daemon = True
    listener.start()
    return listener

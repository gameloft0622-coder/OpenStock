"""Keyboard stand-in for the mic: replays a typed line word by word as streaming partials."""

from __future__ import annotations

import threading
import time
from typing import Callable


def simulate_stream(
    line: str,
    on_partial: Callable[[str], None],
    on_final: Callable[[str], None],
    word_delay_s: float = 0.25,
) -> None:
    words = line.split()
    for i in range(1, len(words)):
        on_partial(" ".join(words[:i]))
        time.sleep(word_delay_s)
    on_final(line.strip())


class TextInput:
    def __init__(self, on_partial, on_final, on_quit, word_delay_s: float = 0.25):
        self.on_partial = on_partial
        self.on_final = on_final
        self.on_quit = on_quit
        self.word_delay_s = word_delay_s

    def start(self) -> None:
        threading.Thread(target=self._loop, name="text-input", daemon=True).start()

    def _loop(self) -> None:
        print("Type a request and press Enter (it streams in word by word, like speech). /quit exits.")
        while True:
            try:
                line = input("> ").strip()
            except (EOFError, KeyboardInterrupt):
                break
            if line in {"/quit", "/exit"}:
                break
            if line:
                simulate_stream(line, self.on_partial, self.on_final, self.word_delay_s)
        self.on_quit()

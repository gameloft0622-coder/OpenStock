import json
import re
import threading
import time

import pytest

from freefall.config import Config, ModelConfig
from freefall.providers.base import Provider
from freefall.screen import Screenshot


class FakeProvider(Provider):
    """Answers with responder(transcript, final, user_text) -> dict."""

    def __init__(self, responder, delay_s=0.0):
        super().__init__(ModelConfig(coordinate_space="pixel"))
        self.responder = responder
        self.delay_s = delay_s
        self.calls: list[str] = []
        self.lock = threading.Lock()

    def image_size(self, w, h):
        return w, h

    def complete(self, system, user_text, image_jpeg_b64):
        with self.lock:
            self.calls.append(user_text)
        time.sleep(self.delay_s)
        m = re.search(r'Transcript \((\w+)[^)]*\): "(.*)"', user_text)
        final = m.group(1) == "FINAL"
        return json.dumps(self.responder(m.group(2), final, user_text))


class FakeCapturer:
    def __init__(self):
        self.count = 0

    def capture(self, size_fn):
        self.count += 1
        return Screenshot("", 1000, 500, 0, 0, 2000, 1000)


class RecordingBackend:
    def __init__(self):
        self.calls = []
        self.lock = threading.Lock()

    def _rec(self, *call):
        with self.lock:
            self.calls.append(call)

    def click(self, x, y, button, clicks): self._rec("click", x, y, button, clicks)
    def move(self, x, y): self._rec("move", x, y)
    def drag(self, x, y, tx, ty): self._rec("drag", x, y, tx, ty)
    def scroll(self, n, x, y): self._rec("scroll", n, x, y)
    def type_text(self, text, enter): self._rec("type", text, enter)
    def hotkey(self, keys): self._rec("hotkey", tuple(keys))
    def launch_app(self, name): self._rec("launch_app", name)
    def open_url(self, url): self._rec("open_url", url)


def wait_for(cond, timeout=5.0):
    end = time.time() + timeout
    while time.time() < end:
        if cond():
            return True
        time.sleep(0.01)
    return False


@pytest.fixture
def fast_config():
    cfg = Config()
    cfg.safety.settle_s = 0
    cfg.safety.action_delay_s = 0
    cfg.safety.confirm_timeout_s = 3
    return cfg

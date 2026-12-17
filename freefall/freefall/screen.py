"""Screen capture and model-space <-> screen-space coordinate mapping."""

from __future__ import annotations

import base64
import io
import math
import sys
from dataclasses import dataclass
from typing import Callable

SizeFn = Callable[[int, int], tuple[int, int]]


@dataclass
class Screenshot:
    jpeg_b64: str
    width: int  # size of the image the model sees
    height: int
    screen_left: int  # monitor geometry in physical pixels
    screen_top: int
    screen_width: int
    screen_height: int
    active_window: str = ""

    def to_screen(self, x: float, y: float, space: str) -> tuple[int, int]:
        """Map a model coordinate to an absolute screen pixel."""
        if space == "norm1000":
            x = x / 1000.0 * self.width
            y = y / 1000.0 * self.height
        x = min(max(x, 0.0), self.width - 1)
        y = min(max(y, 0.0), self.height - 1)
        sx = self.screen_left + round(x * self.screen_width / self.width)
        sy = self.screen_top + round(y * self.screen_height / self.height)
        return sx, sy


def scale_to_fit(width: int, height: int, max_edge: int) -> tuple[int, int]:
    if max_edge <= 0 or max(width, height) <= max_edge:
        return width, height
    f = max_edge / max(width, height)
    return max(1, round(width * f)), max(1, round(height * f))


def claude_resized_size(width: int, height: int, max_edge: int, max_tokens: int) -> tuple[int, int]:
    """The size Claude downsizes an image to (28 px patches, edge and token limits).
    Sending exactly this size means returned coordinates need no correction."""

    def fits(w: int, h: int) -> bool:
        return (
            math.ceil(w / 28) * 28 <= max_edge
            and math.ceil(h / 28) * 28 <= max_edge
            and math.ceil(w / 28) * math.ceil(h / 28) <= max_tokens
        )

    if fits(width, height):
        return width, height
    if height > width:
        h, w = claude_resized_size(height, width, max_edge, max_tokens)
        return w, h
    aspect = width / height
    lo, hi = 1, width
    while lo + 1 < hi:
        mid = (lo + hi) // 2
        if fits(mid, max(round(mid / aspect), 1)):
            lo = mid
        else:
            hi = mid
    return lo, max(round(lo / aspect), 1)


def make_dpi_aware() -> None:
    """On Windows, make capture and mouse coordinates both use physical pixels."""
    if sys.platform != "win32":
        return
    import ctypes

    try:
        ctypes.windll.shcore.SetProcessDpiAwareness(2)  # per-monitor
    except Exception:
        try:
            ctypes.windll.user32.SetProcessDPIAware()
        except Exception:
            pass


def active_window_title() -> str:
    if sys.platform != "win32":
        return ""
    import ctypes

    user32 = ctypes.windll.user32
    hwnd = user32.GetForegroundWindow()
    length = user32.GetWindowTextLengthW(hwnd)
    buf = ctypes.create_unicode_buffer(length + 1)
    user32.GetWindowTextW(hwnd, buf, length + 1)
    return buf.value


class ScreenCapturer:
    def __init__(self, monitor: int = 1, jpeg_quality: int = 75):
        self.monitor = monitor
        self.jpeg_quality = jpeg_quality

    def capture(self, size_fn: SizeFn) -> Screenshot:
        import mss  # imported lazily: needs a desktop session
        from PIL import Image

        # mss handles are per-thread on Windows, so open one per capture.
        with mss.mss() as sct:
            mon = sct.monitors[self.monitor]
            raw = sct.grab(mon)
        img = Image.frombytes("RGB", raw.size, raw.bgra, "raw", "BGRX")
        w, h = size_fn(img.width, img.height)
        if (w, h) != img.size:
            img = img.resize((w, h), Image.LANCZOS)
        buf = io.BytesIO()
        img.save(buf, format="JPEG", quality=self.jpeg_quality)
        return Screenshot(
            jpeg_b64=base64.b64encode(buf.getvalue()).decode("ascii"),
            width=w,
            height=h,
            screen_left=mon["left"],
            screen_top=mon["top"],
            screen_width=mon["width"],
            screen_height=mon["height"],
            active_window=active_window_title(),
        )

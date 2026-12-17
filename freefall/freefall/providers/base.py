"""Provider interface: one vision-model call that returns raw text."""

from __future__ import annotations

from abc import ABC, abstractmethod

from ..config import ModelConfig
from ..screen import scale_to_fit


class ProviderError(RuntimeError):
    pass


class Provider(ABC):
    default_max_edge = 1280

    def __init__(self, cfg: ModelConfig):
        self.cfg = cfg
        self.coordinate_space = (
            cfg.coordinate_space if cfg.coordinate_space != "auto" else self.default_coordinate_space()
        )

    def default_coordinate_space(self) -> str:
        return "pixel"

    def image_size(self, width: int, height: int) -> tuple[int, int]:
        """Size to send the screenshot at."""
        return scale_to_fit(width, height, self.cfg.max_image_edge or self.default_max_edge)

    @abstractmethod
    def complete(self, system: str, user_text: str, image_jpeg_b64: str) -> str:
        """Send system prompt + screenshot + text; return the model's text reply."""

    def describe(self) -> str:
        return f"{type(self).__name__}({self.cfg.model}, coords={self.coordinate_space})"

"""Claude through the official Anthropic SDK."""

from __future__ import annotations

import os
import re

from ..screen import claude_resized_size, scale_to_fit
from .base import Provider, ProviderError

FALLBACK_BETA = "server-side-fallback-2026-07-01"


def _high_res(model: str) -> bool:
    """Claude 4.7 and later process images on the high-resolution tier."""
    m = re.search(r"claude-[a-z]+-(\d+)(?:-(\d+))?", model)
    if not m:
        return True
    major, minor = int(m.group(1)), int(m.group(2) or 0)
    if minor > 20:  # a date suffix, not a minor version
        minor = 0
    return (major, minor) >= (4, 7)


class AnthropicProvider(Provider):
    def __init__(self, cfg):
        super().__init__(cfg)
        try:
            import anthropic
        except ImportError as exc:
            raise ProviderError('install the Claude backend: pip install -e ".[anthropic]"') from exc
        self._anthropic = anthropic
        kwargs = {"timeout": cfg.timeout_s}
        if cfg.api_key_env and os.environ.get(cfg.api_key_env):
            kwargs["api_key"] = os.environ[cfg.api_key_env]
        # Otherwise the SDK resolves ANTHROPIC_API_KEY or an `ant auth login` profile itself.
        self.client = anthropic.Anthropic(**kwargs)

    def image_size(self, width: int, height: int) -> tuple[int, int]:
        # Send exactly the size Claude would resize to, so returned pixels map 1:1.
        limits = (2576, 4784) if _high_res(self.cfg.model) else (1568, 1568)
        w, h = claude_resized_size(width, height, *limits)
        if self.cfg.max_image_edge:
            w, h = scale_to_fit(w, h, self.cfg.max_image_edge)
        return w, h

    def complete(self, system: str, user_text: str, image_jpeg_b64: str) -> str:
        anthropic = self._anthropic
        kwargs = dict(
            model=self.cfg.model,
            max_tokens=self.cfg.max_tokens or 16000,
            system=system,
            output_config={"effort": self.cfg.effort},
            messages=[
                {
                    "role": "user",
                    "content": [
                        {
                            "type": "image",
                            "source": {"type": "base64", "media_type": "image/jpeg", "data": image_jpeg_b64},
                        },
                        {"type": "text", "text": user_text},
                    ],
                }
            ],
        )
        if self.cfg.fallbacks:
            kwargs["betas"] = [FALLBACK_BETA]
            kwargs["fallbacks"] = self.cfg.fallbacks
        try:
            resp = self.client.beta.messages.create(**kwargs)
        except anthropic.AuthenticationError as exc:
            raise ProviderError("Claude auth failed: run `ant auth login` or set ANTHROPIC_API_KEY") from exc
        except anthropic.NotFoundError as exc:
            raise ProviderError(f"unknown Claude model '{self.cfg.model}'") from exc
        except anthropic.RateLimitError as exc:
            raise ProviderError("Claude rate limit hit after retries") from exc
        except anthropic.APIStatusError as exc:
            raise ProviderError(f"Claude API error {exc.status_code}: {exc.message}") from exc
        except anthropic.APIConnectionError as exc:
            raise ProviderError(f"cannot reach the Claude API: {exc}") from exc
        if resp.stop_reason == "refusal":
            raise ProviderError("Claude declined this request")
        return "".join(b.text for b in resp.content if b.type == "text")

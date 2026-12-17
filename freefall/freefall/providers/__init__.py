"""Model backends."""

from __future__ import annotations

from ..config import ModelConfig
from .base import Provider, ProviderError


def make_provider(cfg: ModelConfig) -> Provider:
    if cfg.provider == "ollama":
        from .ollama import OllamaProvider

        return OllamaProvider(cfg)
    if cfg.provider == "openai":
        from .openai_compat import OpenAICompatProvider

        return OpenAICompatProvider(cfg)
    if cfg.provider == "anthropic":
        from .anthropic_provider import AnthropicProvider

        return AnthropicProvider(cfg)
    raise ProviderError(f"unknown provider {cfg.provider!r}")


__all__ = ["Provider", "ProviderError", "make_provider"]

"""Local models through Ollama's /api/chat."""

from __future__ import annotations

import httpx

from .base import Provider, ProviderError


class OllamaProvider(Provider):
    def default_coordinate_space(self) -> str:
        # Qwen3-VL grounds in a relative 0-1000 grid; Qwen2.5-VL and most others in pixels.
        return "norm1000" if "qwen3" in self.cfg.model.lower() else "pixel"

    def __init__(self, cfg):
        super().__init__(cfg)
        self.base_url = (cfg.base_url or "http://localhost:11434").rstrip("/")
        self.client = httpx.Client(timeout=cfg.timeout_s)

    def complete(self, system: str, user_text: str, image_jpeg_b64: str) -> str:
        options = {"temperature": 0, "num_ctx": self.cfg.num_ctx}
        if self.cfg.max_tokens:
            options["num_predict"] = self.cfg.max_tokens
        body = {
            "model": self.cfg.model,
            "stream": False,
            "format": "json",
            "keep_alive": self.cfg.keep_alive,
            "options": options,
            "messages": [
                {"role": "system", "content": system},
                {"role": "user", "content": user_text, "images": [image_jpeg_b64]},
            ],
        }
        try:
            r = self.client.post(f"{self.base_url}/api/chat", json=body)
        except httpx.ConnectError as exc:
            raise ProviderError(
                f"cannot reach Ollama at {self.base_url}; is it running? ({exc})"
            ) from exc
        if r.status_code == 404:
            raise ProviderError(
                f"Ollama has no model '{self.cfg.model}'. Run: ollama pull {self.cfg.model}"
            )
        if r.status_code >= 400:
            raise ProviderError(f"Ollama error {r.status_code}: {r.text[:300]}")
        return r.json().get("message", {}).get("content", "")

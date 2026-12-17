"""Any OpenAI-compatible /chat/completions endpoint (OpenAI, OpenRouter, LM Studio, vLLM...)."""

from __future__ import annotations

import os

import httpx

from .base import Provider, ProviderError


class OpenAICompatProvider(Provider):
    def __init__(self, cfg):
        super().__init__(cfg)
        self.base_url = (cfg.base_url or "https://api.openai.com/v1").rstrip("/")
        key_env = cfg.api_key_env or "OPENAI_API_KEY"
        self.api_key = os.environ.get(key_env, "")
        if not self.api_key and "api.openai.com" in self.base_url:
            raise ProviderError(f"set {key_env} in your environment or .env")
        self.client = httpx.Client(timeout=cfg.timeout_s)

    def complete(self, system: str, user_text: str, image_jpeg_b64: str) -> str:
        body = {
            "model": self.cfg.model,
            "messages": [
                {"role": "system", "content": system},
                {
                    "role": "user",
                    "content": [
                        {"type": "text", "text": user_text},
                        {
                            "type": "image_url",
                            "image_url": {"url": f"data:image/jpeg;base64,{image_jpeg_b64}"},
                        },
                    ],
                },
            ],
        }
        if self.cfg.json_mode:
            body["response_format"] = {"type": "json_object"}
        if self.cfg.max_tokens:
            body["max_tokens"] = self.cfg.max_tokens
        headers = {"Authorization": f"Bearer {self.api_key}"} if self.api_key else {}
        try:
            r = self.client.post(f"{self.base_url}/chat/completions", json=body, headers=headers)
        except httpx.HTTPError as exc:
            raise ProviderError(f"request to {self.base_url} failed: {exc}") from exc
        if r.status_code >= 400:
            raise ProviderError(f"API error {r.status_code}: {r.text[:300]}")
        choices = r.json().get("choices") or [{}]
        return (choices[0].get("message") or {}).get("content") or ""

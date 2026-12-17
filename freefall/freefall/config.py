"""Configuration: TOML file + .env, mapped onto dataclasses."""

from __future__ import annotations

import os
import tomllib
from dataclasses import dataclass, field, fields, is_dataclass
from pathlib import Path
from typing import Any


@dataclass
class ModelConfig:
    provider: str = "ollama"  # ollama | openai | anthropic
    model: str = "qwen3-vl:8b"
    base_url: str = ""  # empty -> provider default
    api_key_env: str = ""  # name of the env var holding the key (cloud backends)
    coordinate_space: str = "auto"  # auto | pixel | norm1000
    max_image_edge: int = 0  # 0 -> provider default
    timeout_s: float = 90.0
    max_tokens: int = 0  # 0 -> provider default
    # Ollama
    num_ctx: int = 8192
    keep_alive: str = "30m"
    # OpenAI-compatible
    json_mode: bool = True
    # Anthropic
    effort: str = "low"  # low | medium | high | xhigh | max
    fallbacks: str = "default"  # server-side refusal fallback; "" disables


@dataclass
class SpeechConfig:
    whisper_model: str = "base"  # tiny | base | small | medium | large-v3 | *.en variants
    language: str = ""  # "" = auto-detect, or "en", "zh", ...
    device: str = "auto"  # auto | cpu | cuda
    compute_type: str = "default"  # default | int8 | float16 ...
    input_device: str = ""  # "" = system default; name substring or index
    vad_threshold: float = 0.0  # RMS; 0 = auto-calibrate from room noise at startup
    end_silence_ms: int = 700  # silence that ends an utterance
    partial_interval_ms: int = 450  # how often to re-transcribe while you talk
    max_utterance_s: float = 30.0
    final_beam_size: int = 5


@dataclass
class SpeculationConfig:
    enabled: bool = True
    min_words: int = 3  # CJK counts one per character
    min_confidence: float = 0.75
    # Actions allowed to run before you finish speaking. Keep this to reversible things.
    speculative_actions: list[str] = field(
        default_factory=lambda: ["open_url", "launch_app", "scroll", "move", "wait"]
    )
    commit_max_extra_words: int = 2  # final transcript may add this many words and still reuse the plan
    commit_similarity: float = 0.9


@dataclass
class SafetyConfig:
    dry_run: bool = False
    confirm_destructive: bool = True
    confirm_timeout_s: float = 12.0
    kill_hotkey: str = "<ctrl>+<alt>+k"
    mute_hotkey: str = "<ctrl>+<alt>+m"
    max_steps: int = 8
    action_delay_s: float = 0.15
    settle_s: float = 0.8  # wait before re-screenshotting after actions


@dataclass
class ScreenConfig:
    monitor: int = 1  # mss index: 1 = primary
    jpeg_quality: int = 75


@dataclass
class Config:
    model: ModelConfig = field(default_factory=ModelConfig)
    speech: SpeechConfig = field(default_factory=SpeechConfig)
    speculation: SpeculationConfig = field(default_factory=SpeculationConfig)
    safety: SafetyConfig = field(default_factory=SafetyConfig)
    screen: ScreenConfig = field(default_factory=ScreenConfig)


class ConfigError(ValueError):
    pass


def _merge(obj: Any, data: dict, path: str) -> None:
    known = {f.name: f for f in fields(obj)}
    for key, value in data.items():
        if key not in known:
            raise ConfigError(f"unknown config key '{path}{key}'")
        current = getattr(obj, key)
        if is_dataclass(current):
            if not isinstance(value, dict):
                raise ConfigError(f"'{path}{key}' must be a table")
            _merge(current, value, f"{path}{key}.")
        else:
            setattr(obj, key, value)


def load_env_file(path: Path) -> None:
    """Minimal .env loader; never overrides variables already set."""
    if not path.is_file():
        return
    for line in path.read_text(encoding="utf-8").splitlines():
        line = line.strip()
        if not line or line.startswith("#") or "=" not in line:
            continue
        key, _, value = line.partition("=")
        key, value = key.strip(), value.strip().strip('"').strip("'")
        if key and key not in os.environ:
            os.environ[key] = value


def load_config(path: str | Path | None) -> Config:
    cfg = Config()
    if path:
        p = Path(path)
        if not p.is_file():
            raise ConfigError(f"config file not found: {p}")
        with p.open("rb") as fh:
            _merge(cfg, tomllib.load(fh), "")
        load_env_file(p.parent / ".env")
    load_env_file(Path.cwd() / ".env")
    validate(cfg)
    return cfg


def validate(cfg: Config) -> None:
    if cfg.model.provider not in {"ollama", "openai", "anthropic"}:
        raise ConfigError("model.provider must be ollama, openai or anthropic")
    if cfg.model.coordinate_space not in {"auto", "pixel", "norm1000"}:
        raise ConfigError("model.coordinate_space must be auto, pixel or norm1000")
    if not 0.0 <= cfg.speculation.min_confidence <= 1.0:
        raise ConfigError("speculation.min_confidence must be in [0, 1]")
    if cfg.safety.max_steps < 1:
        raise ConfigError("safety.max_steps must be >= 1")

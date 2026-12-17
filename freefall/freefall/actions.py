"""Action schema, validation and risk classification."""

from __future__ import annotations

import re
from dataclasses import dataclass, field
from enum import IntEnum
from typing import Any
from urllib.parse import urlparse


class Risk(IntEnum):
    SAFE = 0
    NORMAL = 1
    DESTRUCTIVE = 2


class ActionError(ValueError):
    pass


# type -> (required params, optional params)
SCHEMA: dict[str, tuple[tuple[str, ...], tuple[str, ...]]] = {
    "click": (("x", "y"), ("button", "clicks")),
    "double_click": (("x", "y"), ()),
    "right_click": (("x", "y"), ()),
    "move": (("x", "y"), ()),
    "drag": (("x", "y", "to_x", "to_y"), ()),
    "scroll": (("amount",), ("x", "y")),
    "type": (("text",), ("enter",)),
    "key": (("keys",), ()),
    "launch_app": (("name",), ()),
    "open_url": (("url",), ()),
    "wait": (("seconds",), ()),
}

NUMERIC = {"x", "y", "to_x", "to_y", "amount", "seconds", "clicks"}

KEY_ALIASES = {
    "control": "ctrl", "ctl": "ctrl", "return": "enter", "escape": "esc",
    "windows": "win", "super": "win", "meta": "win", "cmd": "win", "command": "win",
    "del": "delete", "pgdn": "pagedown", "pgup": "pageup", "option": "alt",
    "spacebar": "space", "arrowup": "up", "arrowdown": "down",
    "arrowleft": "left", "arrowright": "right",
}
MODIFIERS = ("ctrl", "alt", "shift", "win")

DESTRUCTIVE_KEYS = {
    "alt+f4", "ctrl+w", "ctrl+shift+w", "ctrl+f4", "delete", "shift+delete",
    "ctrl+shift+delete", "ctrl+alt+delete",
}

DANGEROUS_TEXT = [re.compile(p, re.IGNORECASE) for p in (
    r"\brm\s+-[a-z]*[rf]", r"\bdel\s+/", r"\berase\b", r"\brd\s+/s", r"\brmdir\s+/s",
    r"\bformat\s+[a-z]:", r"\bshutdown\b", r"\bremove-item\b", r"\bdrop\s+(table|database)\b",
    r"\bgit\s+push\b.*--force", r"\breg\s+delete\b", r"\bmkfs\b", r"\bdiskpart\b",
)]


def normalize_keys(keys: str) -> str:
    parts = [p.strip().lower() for p in re.split(r"\s*\+\s*", keys.strip()) if p.strip()]
    if not parts:
        raise ActionError("empty key combo")
    parts = [KEY_ALIASES.get(p, p) for p in parts]
    for p in parts:
        if not re.fullmatch(r"[a-z0-9]+|[^\sa-z0-9]", p):
            raise ActionError(f"bad key name {p!r}")
    mods = [m for m in MODIFIERS if m in parts]
    rest = [p for p in parts if p not in MODIFIERS]
    return "+".join(mods + rest)


@dataclass(frozen=True)
class Action:
    type: str
    params: dict[str, Any] = field(default_factory=dict)
    destructive: bool = False  # flagged by the model

    def get(self, key: str, default: Any = None) -> Any:
        return self.params.get(key, default)

    def describe(self) -> str:
        p = self.params
        t = self.type
        if t in {"click", "double_click", "right_click", "move"}:
            extra = ""
            if t == "click" and (p.get("button", "left") != "left" or p.get("clicks", 1) != 1):
                extra = f" {p.get('button', 'left')}x{p.get('clicks', 1)}"
            return f"{t} ({p['x']:g}, {p['y']:g}){extra}"
        if t == "drag":
            return f"drag ({p['x']:g}, {p['y']:g}) -> ({p['to_x']:g}, {p['to_y']:g})"
        if t == "scroll":
            at = f" at ({p['x']:g}, {p['y']:g})" if "x" in p and "y" in p else ""
            return f"scroll {p['amount']:+g}{at}"
        if t == "type":
            text = p["text"] if len(p["text"]) <= 60 else p["text"][:57] + "..."
            return f"type {text!r}" + (" + enter" if p.get("enter") else "")
        if t == "key":
            return f"key {p['keys']}"
        if t == "launch_app":
            return f"launch_app {p['name']}"
        if t == "open_url":
            return f"open_url {p['url']}"
        if t == "wait":
            return f"wait {p['seconds']:g}s"
        return t


def _num(value: Any, name: str) -> float:
    if isinstance(value, bool):
        raise ActionError(f"{name} must be a number")
    try:
        return float(value)
    except (TypeError, ValueError):
        raise ActionError(f"{name} must be a number, got {value!r}") from None


def parse_action(raw: Any) -> Action:
    if not isinstance(raw, dict):
        raise ActionError(f"action must be an object, got {type(raw).__name__}")
    atype = str(raw.get("type", "")).strip().lower()
    if atype not in SCHEMA:
        raise ActionError(f"unknown action type {atype!r}")
    required, optional = SCHEMA[atype]
    params: dict[str, Any] = {}
    for key in required:
        if key not in raw:
            raise ActionError(f"{atype}: missing '{key}'")
        params[key] = raw[key]
    for key in optional:
        if key in raw and raw[key] is not None:
            params[key] = raw[key]
    for key in list(params):
        if key in NUMERIC:
            params[key] = _num(params[key], key)

    if atype == "click":
        button = str(params.get("button", "left")).lower()
        if button not in {"left", "right", "middle"}:
            raise ActionError(f"click: bad button {button!r}")
        params["button"] = button
        params["clicks"] = int(min(max(params.get("clicks", 1), 1), 3))
    elif atype == "scroll":
        if ("x" in params) != ("y" in params):
            params.pop("x", None)
            params.pop("y", None)
    elif atype == "type":
        if not isinstance(params["text"], str) or params["text"] == "":
            raise ActionError("type: text must be a non-empty string")
        params["enter"] = bool(params.get("enter", False))
    elif atype == "key":
        params["keys"] = normalize_keys(str(params["keys"]))
    elif atype == "launch_app":
        name = str(params["name"]).strip()
        if not name or len(name) > 80 or "\n" in name:
            raise ActionError("launch_app: bad name")
        params["name"] = name
    elif atype == "open_url":
        url = str(params["url"]).strip()
        if "://" not in url:
            if re.match(r"[a-zA-Z][\w+.-]*:(?!\d)", url):  # javascript:, mailto:, file: ...
                raise ActionError(f"open_url: only http(s) URLs allowed, got {url!r}")
            url = "https://" + url
        parsed = urlparse(url)
        if parsed.scheme not in {"http", "https"} or not parsed.netloc:
            raise ActionError(f"open_url: only http(s) URLs allowed, got {url!r}")
        params["url"] = url
    elif atype == "wait":
        params["seconds"] = min(max(params["seconds"], 0.0), 10.0)

    return Action(atype, params, bool(raw.get("destructive", False)))


def classify(action: Action) -> Risk:
    """SAFE actions may run speculatively; DESTRUCTIVE ones need confirmation."""
    if action.destructive:
        return Risk.DESTRUCTIVE
    if action.type == "key" and action.params["keys"] in DESTRUCTIVE_KEYS:
        return Risk.DESTRUCTIVE
    if action.type == "type" and any(p.search(action.params["text"]) for p in DANGEROUS_TEXT):
        return Risk.DESTRUCTIVE
    if action.type in {"move", "scroll", "wait", "open_url", "launch_app"}:
        return Risk.SAFE
    return Risk.NORMAL

"""Prompting and plan parsing. Every provider speaks the same JSON protocol."""

from __future__ import annotations

import json
import re
import sys
from dataclasses import dataclass, field
from typing import TYPE_CHECKING

from .actions import Action, ActionError, parse_action

if TYPE_CHECKING:
    from .providers.base import Provider
    from .screen import Screenshot


class PlanParseError(ValueError):
    pass


@dataclass
class Plan:
    intent: str = ""
    complete: bool = True
    confidence: float = 0.0
    actions: list[Action] = field(default_factory=list)
    done: bool = True
    say: str = ""
    dropped: list[str] = field(default_factory=list)  # invalid actions the model produced


SYSTEM_PROMPT = """\
You are Freefall, a voice-driven agent that operates the user's {os_name} computer by looking at screenshots.

Each turn you get a screenshot ({width}x{height} image) and the user's spoken request. The transcript may be PARTIAL: the user is still talking. Reply with one JSON object and nothing else:
{{
  "intent": "<what the user wants, one short sentence>",
  "complete": <true if the request reads as a finished thought, false if it is cut off mid-sentence>,
  "confidence": <0.0 to 1.0, how sure you are about the intent>,
  "actions": [<actions to perform next, in order>],
  "done": <true if the request is fully satisfied once these actions run>,
  "say": "<optional short reply for the user>"
}}

Actions:
{{"type":"click","x":X,"y":Y}}             left click; optional "button":"right"|"middle", "clicks":2
{{"type":"double_click","x":X,"y":Y}}
{{"type":"right_click","x":X,"y":Y}}
{{"type":"move","x":X,"y":Y}}
{{"type":"drag","x":X,"y":Y,"to_x":X2,"to_y":Y2}}
{{"type":"scroll","amount":N}}             N wheel notches, positive = up, negative = down; optional "x","y"
{{"type":"type","text":"..."}}             types into the focused field; optional "enter":true presses Enter after
{{"type":"key","keys":"ctrl+l"}}           one key or a combo joined with "+"
{{"type":"launch_app","name":"notepad"}}   opens an app by name from the Start menu
{{"type":"open_url","url":"https://..."}}  opens a page in the default browser
{{"type":"wait","seconds":1}}

{coordinate_rule}

Rules:
- Prefer launch_app, open_url and keyboard shortcuts over clicking. They are faster and more reliable.
- Plan only actions you can justify from THIS screenshot. After they run you get a new screenshot, so for multi-step tasks return the first few actions with "done": false.
- For searches, open the site's search URL directly when you can, e.g. https://www.youtube.com/results?search_query=lofi+music
- Add "destructive": true to any action that deletes data, sends a message or email, posts publicly, buys something, submits a form, or closes a window that may hold unsaved work. The user is asked to confirm those.
- If the request needs no computer action (chit-chat, or a question you can answer), return "actions": [] and "done": true, and put the answer in "say".
- If the transcript is partial, plan for the most likely full request, and lower "confidence" when the missing words could change what should happen.
"""

COORD_RULES = {
    "pixel": (
        "Coordinates are pixels in the screenshot: x from 0 (left) to {max_x}, y from 0 (top) "
        "to {max_y}. Aim at the center of the target element."
    ),
    "norm1000": (
        "Coordinates are relative, scaled 0-1000 on both axes: (0,0) is the top-left corner of "
        "the screenshot and (1000,1000) the bottom-right. Aim at the center of the target element."
    ),
}


def os_name() -> str:
    return {"win32": "Windows", "darwin": "macOS"}.get(sys.platform, "Linux")


def build_system_prompt(width: int, height: int, coordinate_space: str) -> str:
    rule = COORD_RULES[coordinate_space].format(max_x=width - 1, max_y=height - 1)
    return SYSTEM_PROMPT.format(os_name=os_name(), width=width, height=height, coordinate_rule=rule)


def build_user_text(
    transcript: str,
    *,
    final: bool,
    history: list[str],
    step: int,
    max_steps: int,
    active_window: str = "",
) -> str:
    state = "FINAL" if final else "PARTIAL, the user is still speaking"
    lines = [f'Transcript ({state}): "{transcript}"']
    if active_window:
        lines.append(f"Active window: {active_window}")
    if final:
        lines.append(f"Step {step + 1} of at most {max_steps}.")
    if history:
        lines.append("Already done:")
        lines.extend(f"- {h}" for h in history)
    return "\n".join(lines)


_FENCE = re.compile(r"```(?:json)?\s*(.*?)```", re.DOTALL)


def extract_json(text: str) -> dict:
    text = text.strip()
    candidates = [text]
    candidates += _FENCE.findall(text)
    start, end = text.find("{"), text.rfind("}")
    if start != -1 and end > start:
        candidates.append(text[start : end + 1])
    for cand in candidates:
        try:
            data = json.loads(cand)
        except (json.JSONDecodeError, ValueError):
            continue
        if isinstance(data, dict):
            return data
    raise PlanParseError(f"no JSON object in model reply: {text[:200]!r}")


def _as_bool(value, default: bool) -> bool:
    if isinstance(value, bool):
        return value
    if isinstance(value, str):
        return value.strip().lower() in {"true", "yes", "1"}
    if isinstance(value, (int, float)):
        return bool(value)
    return default


def parse_plan(text: str) -> Plan:
    data = extract_json(text)
    raw_actions = data.get("actions") or []
    if isinstance(raw_actions, dict):
        raw_actions = [raw_actions]
    if not isinstance(raw_actions, list):
        raw_actions = []
    actions, dropped = [], []
    for raw in raw_actions:
        try:
            actions.append(parse_action(raw))
        except ActionError as exc:
            dropped.append(str(exc))
    try:
        confidence = float(data.get("confidence", 0.0))
    except (TypeError, ValueError):
        confidence = 0.0
    return Plan(
        intent=str(data.get("intent", "") or ""),
        complete=_as_bool(data.get("complete"), True),
        confidence=min(max(confidence, 0.0), 1.0),
        actions=actions,
        done=_as_bool(data.get("done"), True),
        say=str(data.get("say", "") or ""),
        dropped=dropped,
    )


def make_plan(
    provider: "Provider",
    transcript: str,
    shot: "Screenshot",
    *,
    final: bool,
    history: list[str] | None = None,
    step: int = 0,
    max_steps: int = 8,
) -> Plan:
    system = build_system_prompt(shot.width, shot.height, provider.coordinate_space)
    user = build_user_text(
        transcript,
        final=final,
        history=history or [],
        step=step,
        max_steps=max_steps,
        active_window=shot.active_window,
    )
    raw = provider.complete(system, user, shot.jpeg_b64)
    try:
        return parse_plan(raw)
    except PlanParseError:
        retry = user + "\n\nYour previous reply was not valid JSON. Reply with only the JSON object."
        return parse_plan(provider.complete(system, retry, shot.jpeg_b64))

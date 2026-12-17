# Freefall (Python)

A voice-driven computer-use agent: you talk, it sees your screen, and it starts acting **before you finish the sentence**. Any vision model works: local Ollama by default, Claude, or any OpenAI-compatible endpoint. Windows first, and macOS/Linux (X11) work too.

```
mic ─► VAD ─► faster-whisper ──partial──► speculator ──► screenshot + model ──► safe actions run now
                              └─final───► commit the speculative plan, or replan from the current screen
                                          └─► screenshot → plan → act loop until done (max_steps)
```

## How "acting before you finish speaking" works

1. While you speak, the transcript is re-run every ~450 ms. Once 3 or more words are heard, the partial transcript and a screenshot go to the model, with one call in flight at a time.
2. If the model is confident (≥ 0.75), the plan's leading **safe** actions (`open_url`, `launch_app`, `scroll`, `move`, `wait`) run immediately. Slow steps like a browser launch or page load overlap with your speech.
3. When you stop talking, Freefall takes one of two paths:
   - **commit**: the final words match the speculated ones (at most 2 extra words), the model judged the request complete, and the screen hasn't changed since. The rest of that plan runs with **no new model call**.
   - **replan**: anything else. A fresh screenshot and the list of actions already done go to the model, which continues or corrects from there.
4. Clicks, typing and key combos never run speculatively. Destructive actions never run speculatively and always ask for a spoken "yes" first. Destructive means delete, send, close, purchase, `alt+f4`, `rm -rf`, and so on; the model flags these and a heuristic double-checks.

## Setup (Windows)

```powershell
winget install Python.Python.3.12
winget install Ollama.Ollama
ollama pull qwen3-vl:8b                 # ~6 GB; qwen3-vl:4b for smaller GPUs

git clone https://github.com/gameloft0622-coder/OpenStock
cd OpenStock
git checkout claude/zen-lovelace-d0kmu8
cd freefall
py -3.12 -m venv .venv
.venv\Scripts\activate
pip install -e ".[voice]"               # add ,anthropic for the Claude backend
copy config.example.toml config.toml
```

## Run

```powershell
freefall --check                        # screenshot + one model call: is everything wired?
freefall --text --dry-run               # type requests, see the plan, nothing is clicked
freefall --text                         # type requests (streamed word by word, so speculation works)
freefall                                # voice mode
freefall --once "open youtube and search for lofi beats"
freefall --list-mics
freefall --provider anthropic --model claude-opus-5-5
```

Kill switch: **Ctrl+Alt+K** stops everything, or slam the mouse into a screen corner (pyautogui failsafe). **Ctrl+Alt+M** mutes the mic. Say "stop" or "never mind" to cancel. Speaking a new request mid-task cancels the current one.

## Models

| Backend | Config | Notes |
|---|---|---|
| Ollama (default) | `provider="ollama"`, `model="qwen3-vl:8b"` | Free and private. Qwen3-VL uses a 0–1000 grid (`coordinate_space` auto-detects); `qwen2.5vl:7b` uses pixels. Clicks are the weak spot of 4–8B models; Freefall prompts them to prefer URLs, app launch and shortcuts. |
| Claude | `provider="anthropic"`, `model="claude-opus-5-5"` | Best grounding. Auth: `ant auth login` (or set `ANTHROPIC_API_KEY`). Screenshots are sent at exactly the size Claude processes, so pixel coordinates map 1:1. `effort="low"` for latency. Server-side refusal fallback is on (`fallbacks="default"`); set `""` to turn it off. |
| OpenAI-compatible | `provider="openai"`, `base_url`, `api_key_env`, `model` | OpenAI, OpenRouter, LM Studio, vLLM, and anything else with `/chat/completions` + image input. This is how you use your own subscription or another decision model. |

## Layout

| File | Role |
|---|---|
| `freefall/speech.py` | Mic capture, energy VAD with auto-calibration, utterance segmentation, streaming faster-whisper |
| `freefall/speculator.py` | Speculation state machine: when to launch, what may run early, commit vs replan |
| `freefall/agent.py` | Event loop, speculation/task workers, barge-in, kill, spoken confirmation |
| `freefall/planner.py` | One JSON protocol for every model: prompt, robust parsing, one retry |
| `freefall/actions.py` | Action schema, validation (http(s)-only URLs, clamped waits), risk classification |
| `freefall/executor.py` | pyautogui backend (DPI-aware, non-ASCII typing via clipboard, Start-menu app launch), dry-run backend |
| `freefall/screen.py` | mss capture, downscale, model-space → physical-pixel mapping across monitors |
| `freefall/providers/` | Ollama, OpenAI-compatible, Anthropic |

## Tests

```powershell
pip install -e ".[dev]"
pytest
```

The tests cover parsing, risk rules, coordinate mapping, the speculation state machine, the segmenter, and end-to-end agent flows with a fake model. Those flows include speculative execution before the final transcript, commit without a second model call, replan with history, the multi-step loop, spoken confirm/deny and the kill switch.

## Limits

- Grounding quality is the model's. Small local VLMs misclick, so keep `confirm_destructive` on and start with `--dry-run`.
- Whisper re-transcribes the whole utterance for each partial. That is fine for a request of a few seconds; on CPU keep `whisper_model` at `base` or `small`.
- Always-on VAD hears everything, including videos. Mute with Ctrl+Alt+M when you aren't using it.
- Linux needs `python3-tk` for pyautogui. Wayland blocks synthetic input, so use X11.

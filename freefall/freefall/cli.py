"""Command-line entry point."""

from __future__ import annotations

import argparse
import logging
import sys
import threading
import time
from pathlib import Path

from .config import ConfigError, load_config

log = logging.getLogger("freefall")


def parse_args(argv):
    p = argparse.ArgumentParser(
        prog="freefall", description="Talk; it sees your screen and acts before you finish speaking."
    )
    p.add_argument("-c", "--config", help="TOML config (default: ./config.toml if present)")
    p.add_argument("--text", action="store_true", help="type requests instead of speaking")
    p.add_argument("--once", metavar="REQUEST", help="run one request and exit")
    p.add_argument("--dry-run", action="store_true", help="log actions instead of doing them")
    p.add_argument("--check", action="store_true", help="test screen capture and the model, then exit")
    p.add_argument("--list-mics", action="store_true", help="list audio input devices and exit")
    p.add_argument("--provider", choices=["ollama", "openai", "anthropic"])
    p.add_argument("--model")
    p.add_argument("--base-url")
    p.add_argument("--no-speculation", action="store_true", help="wait for the full sentence")
    p.add_argument("-v", "--verbose", action="store_true")
    return p.parse_args(argv)


def setup_logging(verbose: bool) -> None:
    if hasattr(sys.stdout, "reconfigure"):
        sys.stdout.reconfigure(errors="replace")
    logging.basicConfig(
        level=logging.DEBUG if verbose else logging.INFO,
        format="%(asctime)s %(message)s",
        datefmt="%H:%M:%S",
        stream=sys.stdout,
    )
    for noisy in ("httpx", "httpcore", "faster_whisper", "anthropic"):
        logging.getLogger(noisy).setLevel(logging.WARNING)


def main(argv=None) -> int:
    args = parse_args(argv)
    setup_logging(args.verbose)

    config_path = args.config or ("config.toml" if Path("config.toml").is_file() else None)
    try:
        cfg = load_config(config_path)
    except ConfigError as exc:
        log.error("config: %s", exc)
        return 2
    if args.provider:
        cfg.model.provider = args.provider
    if args.model:
        cfg.model.model = args.model
    if args.base_url:
        cfg.model.base_url = args.base_url
    if args.dry_run:
        cfg.safety.dry_run = True
    if args.no_speculation:
        cfg.speculation.enabled = False

    if args.list_mics:
        import sounddevice as sd

        print(sd.query_devices())
        return 0

    from .agent import Agent
    from .executor import Executor, LogBackend, PyAutoGuiBackend
    from .hotkeys import start_hotkeys
    from .providers import ProviderError, make_provider
    from .screen import ScreenCapturer, make_dpi_aware
    from .speculator import Speculator

    make_dpi_aware()
    try:
        provider = make_provider(cfg.model)
    except ProviderError as exc:
        log.error("model: %s", exc)
        return 2
    capturer = ScreenCapturer(cfg.screen.monitor, cfg.screen.jpeg_quality)
    log.info("[model] %s", provider.describe())

    if args.check:
        return run_check(provider, capturer)

    try:
        backend = LogBackend() if cfg.safety.dry_run else PyAutoGuiBackend()
    except (Exception, SystemExit) as exc:  # pyautogui calls sys.exit() on some Linux setups
        log.error("[input] cannot load pyautogui: %s", exc)
        return 2
    executor = Executor(
        backend,
        provider.coordinate_space,
        confirm=lambda _: False,  # replaced by the agent
        confirm_destructive=cfg.safety.confirm_destructive,
        speculative_types=set(cfg.speculation.speculative_actions),
        action_delay_s=cfg.safety.action_delay_s,
    )
    agent = Agent(cfg, provider, capturer, executor, Speculator(cfg.speculation))
    if cfg.safety.dry_run:
        log.info("[dry-run] actions are logged, not performed (one planning step per request)")

    if args.once:
        loop = threading.Thread(target=agent.run, daemon=True)
        loop.start()
        agent.final(args.once)
        agent.idle.wait()
        agent.stop()
        return 0

    start_hotkeys({cfg.safety.kill_hotkey: agent.kill})
    if args.text:
        from .textinput import TextInput

        def quit_when_idle():
            agent.idle.wait(timeout=120)  # let the last request finish
            agent.stop()

        TextInput(agent.partial, agent.final, quit_when_idle).start()
    else:
        from .speech import StreamingTranscriber

        mic = StreamingTranscriber(cfg.speech, agent.partial, agent.final)
        try:
            mic.start()
        except Exception as exc:
            log.error('[mic] cannot start (%s). Install voice extras: pip install -e ".[voice]", '
                      "or use --text", exc)
            return 2
        start_hotkeys({cfg.safety.mute_hotkey: mic.toggle_mute})
    log.info("[ready] kill switch: %s   (or slam the mouse into a screen corner)", cfg.safety.kill_hotkey)
    try:
        agent.run()
    except KeyboardInterrupt:
        agent.stop()
    return 0


def run_check(provider, capturer) -> int:
    from .planner import extract_json

    t = time.time()
    shot = capturer.capture(provider.image_size)
    log.info("[check] screenshot %dx%d -> %dx%d sent to model (%.2fs), active window: %r",
             shot.screen_width, shot.screen_height, shot.width, shot.height, time.time() - t,
             shot.active_window)
    t = time.time()
    raw = provider.complete(
        'Describe the screenshot. Reply with JSON only: {"description": "<one sentence>"}',
        "What is on the screen right now?",
        shot.jpeg_b64,
    )
    try:
        text = extract_json(raw).get("description", raw)
    except ValueError:
        text = raw
    log.info("[check] model replied in %.1fs: %s", time.time() - t, text)
    return 0

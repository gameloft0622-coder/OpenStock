"""Freefall (voice + screen agent) on Windows, fully local via Ollama.

    python freefall_pc.py setup                 # one-time install
    python freefall_pc.py doctor                # what's missing
    python freefall_pc.py dry "open notepad"    # plan only, injects nothing
    python freefall_pc.py live "open notepad"   # real mouse/keyboard (asks first)
    python freefall_pc.py voice [--live]        # talk instead of typing

Esc twice stops the agent. Touching the mouse or keyboard pauses it.
Upstream: https://github.com/walidboulanouar/freefall (Windows = preview).
"""

from __future__ import annotations

import argparse
import os
import shutil
import subprocess
import sys
import time
import urllib.request
from pathlib import Path

REPO = "https://github.com/walidboulanouar/freefall"
HOME = Path(os.environ.get("AI_PC_HOME", Path.home() / "ai"))
SRC = HOME / "freefall"
VENV = SRC / ".venv"
EXE = VENV / ("Scripts" if os.name == "nt" else "bin") / ("freefall.exe" if os.name == "nt" else "freefall")
CONFIG = Path.home() / ".config" / "freefall" / "config.toml"

# Vision is required: the planner reads screenshots. Override with FREEFALL_MODEL.
MODEL = os.environ.get("FREEFALL_MODEL", "qwen3-vl:8b")
STT = os.environ.get("FREEFALL_STT", "parakeet:v3")  # on-device, ~670 MB, no key
OLLAMA = "http://localhost:11434"


def run(cmd: list[str | Path], **kw) -> None:
    print("+", " ".join(map(str, cmd)), flush=True)
    subprocess.run([str(c) for c in cmd], check=True, **kw)


def need(tool: str, winget_id: str) -> None:
    if shutil.which(tool):
        return
    if os.name == "nt" and shutil.which("winget"):
        run(["winget", "install", "-e", "--id", winget_id, "--accept-source-agreements", "--accept-package-agreements"])
        sys.exit(f"Installed {tool}. Open a NEW terminal (to refresh PATH) and re-run setup.")
    sys.exit(f"{tool} not found. Install it ({winget_id}) and re-run.")


def find_python() -> list[str]:
    """Local speech-to-text needs CPython 3.12 or 3.13."""
    for ver in ("3.13", "3.12"):
        cmd = ["py", f"-{ver}"] if os.name == "nt" else [f"python{ver}"]
        if shutil.which(cmd[0]) and subprocess.run(cmd + ["-c", "pass"], capture_output=True).returncode == 0:
            return cmd
    if sys.version_info[:2] in ((3, 12), (3, 13)):
        return [sys.executable]
    sys.exit("Need Python 3.12 or 3.13 (local speech model). Run: winget install -e --id Python.Python.3.13")


def ollama_up() -> bool:
    try:
        urllib.request.urlopen(f"{OLLAMA}/api/tags", timeout=3)
        return True
    except OSError:
        return False


def ensure_ollama() -> None:
    need("ollama", "Ollama.Ollama")
    if not ollama_up():
        subprocess.Popen(["ollama", "serve"], stdout=subprocess.DEVNULL, stderr=subprocess.DEVNULL,
                         creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0))
        for _ in range(30):
            if ollama_up():
                break
            time.sleep(1)
        else:
            sys.exit("Ollama did not start. Launch the Ollama app, then retry.")


def write_config() -> None:
    CONFIG.parent.mkdir(parents=True, exist_ok=True)
    if CONFIG.exists():
        CONFIG.with_suffix(".toml.bak").write_text(CONFIG.read_text(encoding="utf-8"), encoding="utf-8")
    CONFIG.write_text(
        "# Written by freefall_pc.py: everything stays on this PC.\n"
        f'provider = "ollama:{MODEL}"\n'
        'decider = "local"      # offline heuristics, no key\n'
        f'stt = "{STT}"\n'
        'grounder = ""          # no hosted pointer model; use UI Automation only\n'
        "\n[base_urls]\n"
        f'ollama = "{OLLAMA}/v1"\n',
        encoding="utf-8",
    )
    print(f"wrote {CONFIG}")


def setup(_args) -> None:
    need("git", "Git.Git")
    py = find_python()
    ensure_ollama()
    run(["ollama", "pull", MODEL])

    HOME.mkdir(parents=True, exist_ok=True)
    if (SRC / ".git").exists():
        run(["git", "-C", SRC, "pull", "--ff-only"])
    else:
        run(["git", "clone", "--depth", "1", REPO, SRC])

    if not EXE.exists():
        run(py + ["-m", "venv", VENV])
    pip = [VENV / ("Scripts" if os.name == "nt" else "bin") / "python", "-m", "pip"]
    run(pip + ["install", "-q", "--upgrade", "pip"])
    run(pip + ["install", "-q", "-e", ".[voice,local-stt]"], cwd=SRC)

    write_config()
    run([EXE, "speech-model", "install", STT])
    run([EXE, "run", "--provider", "fake:demo", "--decider", "local", "--text", "hi"])  # offline smoke test
    print("\nDone. Try:  python freefall_pc.py dry \"open notepad and type hello\"")


def freefall(*extra: str) -> None:
    if not EXE.exists():
        sys.exit("Not installed. Run: python freefall_pc.py setup")
    ensure_ollama()
    sys.exit(subprocess.run([str(EXE), *extra]).returncode)


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup").set_defaults(func=setup)
    sub.add_parser("doctor").set_defaults(func=lambda a: freefall("doctor"))
    for name, mode in (("dry", "--dry-run"), ("live", "--live")):
        s = sub.add_parser(name)
        s.add_argument("text", help="what to do, in plain words")
        s.add_argument("--max-turns", type=int)
        s.set_defaults(func=lambda a, m=mode: freefall(
            "run", m, "--text", a.text, *(["--max-turns", str(a.max_turns)] if a.max_turns else [])))
    v = sub.add_parser("voice")
    v.add_argument("--live", action="store_true", help="act for real (default: dry run)")
    v.set_defaults(func=lambda a: freefall("run", "--voice", "--live" if a.live else "--dry-run"))
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

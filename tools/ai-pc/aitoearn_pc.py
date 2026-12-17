"""AiToEarn (AI content -> multi-platform publishing) on Windows via Docker, LLM = local Ollama.

    python aitoearn_pc.py setup     # clone, generate secrets, point AI at Ollama
    python aitoearn_pc.py up        # start stack, open http://localhost:8080
    python aitoearn_pc.py status    # containers + Ollama reachability from Docker
    python aitoearn_pc.py logs [svc]
    python aitoearn_pc.py down

Needs Docker Desktop (WSL2 backend) running. Upstream: https://github.com/yikart/AiToEarn
Optional: set AITOEARN_RELAY_KEY (from aitoearn.ai) before setup to publish to
Douyin/Xiaohongshu/TikTok/etc. without registering your own developer apps.
"""

from __future__ import annotations

import argparse
import os
import secrets
import shutil
import subprocess
import sys
import time
import urllib.request
import webbrowser
from pathlib import Path

REPO = "https://github.com/yikart/AiToEarn"
HOME = Path(os.environ.get("AI_PC_HOME", Path.home() / "ai"))
SRC = HOME / "AiToEarn"
AI_CFG = Path("project/aitoearn-backend/apps/aitoearn-ai/config/config.yaml")
SERVER_CFG = Path("project/aitoearn-backend/apps/aitoearn-server/config/config.yaml")

MODEL = os.environ.get("AITOEARN_MODEL", "qwen3:8b")  # text drafting + comment replies
OLLAMA_FROM_DOCKER = os.environ.get("AITOEARN_OLLAMA_URL", "http://host.docker.internal:11434/v1")
URL = "http://localhost:8080"


def run(cmd: list[str | Path], **kw) -> subprocess.CompletedProcess:
    print("+", " ".join(map(str, cmd)), flush=True)
    return subprocess.run([str(c) for c in cmd], check=kw.pop("check", True), **kw)


def yaml_mod():
    try:
        import yaml
    except ImportError:
        run([sys.executable, "-m", "pip", "install", "-q", "pyyaml"])
        import yaml
    return yaml


def need(tool: str, hint: str) -> None:
    if not shutil.which(tool):
        sys.exit(f"{tool} not found. {hint}")


def need_docker() -> None:
    need("docker", "Install Docker Desktop: winget install -e --id Docker.DockerDesktop")
    if subprocess.run(["docker", "info"], capture_output=True).returncode:
        sys.exit("Docker is installed but not running. Start Docker Desktop and retry.")


def patch_configs(root: Path, model: str, ollama_url: str, relay_key: str = "") -> str:
    """Fill secrets and route the OpenAI-compatible channel to Ollama. Returns JWT secret."""
    yaml = yaml_mod()
    ai_path, srv_path = root / AI_CFG, root / SERVER_CFG
    ai = yaml.safe_load(ai_path.read_text(encoding="utf-8"))
    srv = yaml.safe_load(srv_path.read_text(encoding="utf-8"))

    # Reuse existing secrets so re-running setup doesn't log everyone out.
    secret = srv["auth"].get("secret") or secrets.token_urlsafe(48)
    internal = srv["auth"].get("internalToken") or secrets.token_urlsafe(32)
    for cfg in (ai, srv):
        cfg["auth"]["secret"], cfg["auth"]["internalToken"] = secret, internal

    a = ai["ai"]
    a["openai"].update(apiKey="ollama", baseUrl=ollama_url)  # SDK needs a non-empty key
    chat = a["models"]["chat"]
    chat[:] = [m for m in chat if m.get("channel") != "openai" or m["name"] != model]
    chat.insert(0, {
        "name": model, "description": f"{model} (local Ollama)", "tags": [], "channel": "openai",
        "scenes": ["web", "comment", "draft-generation"],
        "inputModalities": ["text"], "outputModalities": ["text"],
    })
    a["draftGeneration"]["planner"]["defaultModel"] = model
    if relay_key:
        a["relay"]["apiKey"] = relay_key

    for path, data in ((ai_path, ai), (srv_path, srv)):
        bak = path.with_suffix(".yaml.orig")
        if not bak.exists():
            bak.write_bytes(path.read_bytes())
        path.write_text(yaml.safe_dump(data, sort_keys=False, allow_unicode=True), encoding="utf-8")
    (root / ".env").write_text(f"JWT_SECRET={secret}\n", encoding="utf-8")  # compose reads this
    return secret


def setup(_args) -> None:
    need("git", "winget install -e --id Git.Git")
    need("ollama", "winget install -e --id Ollama.Ollama")
    need_docker()
    run(["ollama", "pull", MODEL])
    HOME.mkdir(parents=True, exist_ok=True)
    if (SRC / ".git").exists():
        # Restore pristine configs so the pull can't conflict; patch_configs reapplies.
        for p in (AI_CFG, SERVER_CFG):
            run(["git", "-C", SRC, "checkout", "--", p.as_posix()])
        run(["git", "-C", SRC, "pull", "--ff-only"])
    else:
        run(["git", "clone", "--depth", "1", REPO, SRC])
    patch_configs(SRC, MODEL, OLLAMA_FROM_DOCKER, os.environ.get("AITOEARN_RELAY_KEY", ""))
    print(f"\nConfigured {SRC}. Next: python aitoearn_pc.py up")


def compose(*args: str, check: bool = True):
    need_docker()
    if not (SRC / ".env").exists():
        sys.exit("Not set up. Run: python aitoearn_pc.py setup")
    return run(["docker", "compose", *args], cwd=SRC, check=check)


def up(_args) -> None:
    compose("up", "-d")
    print(f"Waiting for {URL} (first start pulls images, can take several minutes)...")
    for _ in range(180):
        try:
            urllib.request.urlopen(URL, timeout=3)
            break
        except OSError:
            time.sleep(5)
    else:
        sys.exit("Not up after 15 min. Check: python aitoearn_pc.py logs")
    print(f"Up: {URL}")
    webbrowser.open(URL)


def status(_args) -> None:
    compose("ps")
    probe = OLLAMA_FROM_DOCKER.rsplit("/v1", 1)[0] + "/api/tags"
    r = run(["docker", "run", "--rm", "curlimages/curl:latest", "-sf", "-m", "5", probe],
            check=False, capture_output=True, text=True)
    if r.returncode == 0:
        print("Ollama reachable from Docker: OK")
    else:
        print("Ollama NOT reachable from Docker. Fix: set user env var OLLAMA_HOST=0.0.0.0, "
              "restart Ollama, allow port 11434 in Windows Firewall for private networks only.")


def main() -> None:
    p = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    sub = p.add_subparsers(dest="cmd", required=True)
    sub.add_parser("setup").set_defaults(func=setup)
    sub.add_parser("up").set_defaults(func=up)
    sub.add_parser("down").set_defaults(func=lambda a: compose("down"))
    sub.add_parser("status").set_defaults(func=status)
    lg = sub.add_parser("logs")
    lg.add_argument("service", nargs="?", default="aitoearn-ai")
    lg.set_defaults(func=lambda a: compose("logs", "--tail", "200", "-f", a.service))
    args = p.parse_args()
    args.func(args)


if __name__ == "__main__":
    main()

#!/usr/bin/env python3
"""Install Orca (https://github.com/stablyai/orca) on this PC and register the OpenStock checkout.

Orca runs several coding agents (Claude Code, Codex, ...) in parallel git worktrees.
The repo's orca.yaml and .worktreeinclude tell Orca how to prepare each worktree.

Usage:
    python scripts/setup_orca.py              # install if missing, then register this repo
    python scripts/setup_orca.py --upgrade    # reinstall the latest release first
    python scripts/setup_orca.py --skip-install
    python scripts/setup_orca.py --dry-run    # print what would happen

Standard library only. Works on Windows, macOS and Linux.
"""
from __future__ import annotations

import argparse
import json
import os
import platform
import shutil
import subprocess
import sys
import tempfile
import time
import urllib.request
from pathlib import Path

RELEASE = "https://github.com/stablyai/orca/releases/latest/download/"
ASSETS = {
    ("Darwin", "arm64"): "orca-macos-arm64.dmg",
    ("Darwin", "x86_64"): "orca-macos-x64.dmg",
    ("Windows", "any"): "orca-windows-setup.exe",
    ("Linux", "any"): "orca-linux.AppImage",
}
# Bare `orca` in Homebrew is an unrelated Plotly cask; always use the full tap name.
BREW_CASK = "stablyai/orca/orca"
REPO_ROOT = Path(__file__).resolve().parent.parent
SYSTEM = platform.system()
DRY = False


def log(msg: str) -> None:
    print(f"[orca-setup] {msg}", flush=True)


def run(cmd: list[str], check: bool = True, capture: bool = False) -> subprocess.CompletedProcess:
    log("$ " + " ".join(cmd))
    if DRY:
        return subprocess.CompletedProcess(cmd, 0, "", "")
    return subprocess.run(cmd, check=check, text=True, capture_output=capture)


def download(asset: str, dest: Path) -> Path:
    url = RELEASE + asset
    log(f"Downloading {url}")
    if DRY:
        return dest
    req = urllib.request.Request(url, headers={"User-Agent": "openstock-orca-setup"})
    with urllib.request.urlopen(req, timeout=60) as resp, open(dest, "wb") as out:
        total = int(resp.headers.get("Content-Length") or 0)
        done = 0
        while chunk := resp.read(1 << 20):
            out.write(chunk)
            done += len(chunk)
            if total:
                print(f"\r  {done * 100 // total:3d}%  {done >> 20} / {total >> 20} MiB", end="", flush=True)
    print()
    return dest


# ---------------------------------------------------------------- detection

def app_installed() -> bool:
    if SYSTEM == "Darwin":
        return Path("/Applications/Orca.app").exists() or (Path.home() / "Applications/Orca.app").exists()
    if SYSTEM == "Windows":
        local = Path(os.environ.get("LOCALAPPDATA", ""))
        candidates = [local / "Programs/Orca/Orca.exe", local / "Programs/orca/Orca.exe",
                      Path(os.environ.get("ProgramFiles", r"C:\Program Files")) / "Orca/Orca.exe"]
        return any(p.exists() for p in candidates)
    return linux_appimage().exists() or shutil.which("orca-ide") is not None


def linux_appimage() -> Path:
    return Path.home() / "Applications" / "Orca.AppImage"


def find_cli() -> str | None:
    # On Linux `orca` is GNOME's screen reader; Orca's CLI is `orca-ide`.
    name = "orca-ide" if SYSTEM == "Linux" else "orca"
    found = shutil.which(name)
    if found:
        return found
    if SYSTEM == "Darwin":
        bundled = Path("/Applications/Orca.app/Contents/Resources/bin/orca")
        return str(bundled) if bundled.exists() else None
    return None


# ---------------------------------------------------------------- install

def install_macos() -> None:
    if shutil.which("brew"):
        sub = "upgrade" if app_installed() else "install"
        run(["brew", sub, "--cask", BREW_CASK])
        return
    arch = "arm64" if platform.machine() == "arm64" else "x86_64"
    with tempfile.TemporaryDirectory() as tmp:
        dmg = download(ASSETS[("Darwin", arch)], Path(tmp) / "orca.dmg")
        mount = Path(tmp) / "mnt"
        run(["hdiutil", "attach", "-nobrowse", "-quiet", "-mountpoint", str(mount), str(dmg)])
        try:
            if not DRY and Path("/Applications/Orca.app").exists():
                shutil.rmtree("/Applications/Orca.app")
            run(["cp", "-R", str(mount / "Orca.app"), "/Applications/"])
        finally:
            run(["hdiutil", "detach", "-quiet", str(mount)], check=False)


def install_windows() -> None:
    tmp = Path(tempfile.gettempdir()) / "orca-windows-setup.exe"
    download(ASSETS[("Windows", "any")], tmp)
    log("Running the Orca installer (finish the wizard if it shows one)...")
    run([str(tmp)])


def install_linux() -> None:
    target = linux_appimage()
    if not DRY:
        target.parent.mkdir(parents=True, exist_ok=True)
    download(ASSETS[("Linux", "any")], target)
    if not DRY:
        target.chmod(0o755)
    log(f"Installed {target}. On Arch you can use `yay -S stably-orca-bin` instead.")


def install() -> None:
    {"Darwin": install_macos, "Windows": install_windows, "Linux": install_linux}[SYSTEM]()


# ---------------------------------------------------------------- register repo

def register_repo(cli: str) -> None:
    run([cli, "open", "--json"], check=False)
    status = None
    for _ in range(20):  # runtime can take a few seconds after launch
        res = run([cli, "status", "--json"], check=False, capture=True)
        if res.returncode == 0:
            status = res
            break
        if DRY:
            break
        time.sleep(1.5)
    if status is None and not DRY:
        log("Orca runtime did not answer. Open Orca once, then rerun with --skip-install.")
        return

    repo_path = str(REPO_ROOT)
    res = run([cli, "repo", "list", "--json"], check=False, capture=True)
    if res.returncode == 0 and res.stdout:
        try:
            listed = json.dumps(json.loads(res.stdout))
            norm = repo_path.replace("\\", "/").lower()
            if norm in listed.replace("\\\\", "/").replace("\\", "/").lower():
                log(f"Repo already registered in Orca: {repo_path}")
                return
        except json.JSONDecodeError:
            pass
    run([cli, "repo", "add", "--path", repo_path, "--json"], check=False)
    log(f"Registered {repo_path} in Orca.")


# ---------------------------------------------------------------- main

def preflight() -> None:
    missing = [f for f in ("orca.yaml", ".worktreeinclude") if not (REPO_ROOT / f).exists()]
    if missing:
        log(f"Warning: {', '.join(missing)} not found in {REPO_ROOT}; worktrees won't auto-setup.")
    if not (REPO_ROOT / ".env").exists():
        log("Note: no .env yet. Copy .env.example to .env so new worktrees inherit it.")
    for tool in ("git", "node", "npm"):
        if not shutil.which(tool):
            log(f"Warning: `{tool}` not on PATH; the orca.yaml setup script needs it.")
    if not (shutil.which("claude") or shutil.which("codex")):
        log("Note: no `claude` or `codex` CLI found. Orca drives your own agent CLI; install one.")


def main() -> int:
    global DRY
    ap = argparse.ArgumentParser(description=__doc__, formatter_class=argparse.RawDescriptionHelpFormatter)
    ap.add_argument("--upgrade", action="store_true", help="reinstall the latest release")
    ap.add_argument("--skip-install", action="store_true", help="only register the repo")
    ap.add_argument("--dry-run", action="store_true", help="print actions without running them")
    args = ap.parse_args()
    DRY = args.dry_run

    if SYSTEM not in ("Darwin", "Windows", "Linux"):
        log(f"Unsupported OS: {SYSTEM}")
        return 1

    log(f"{SYSTEM} {platform.machine()} | repo {REPO_ROOT}")
    preflight()

    if not args.skip_install:
        if app_installed() and not args.upgrade:
            log("Orca already installed (use --upgrade to reinstall).")
        else:
            install()

    cli = find_cli()
    if not cli:
        log("Orca CLI not on PATH. In Orca: Settings -> General -> Orca CLI -> Register, "
            "then rerun: python scripts/setup_orca.py --skip-install")
        return 0
    register_repo(cli)
    log("Done. In Orca, create a worktree on OpenStock; orca.yaml runs `npm ci` and opens Agent/Dev/Test tabs.")
    return 0


if __name__ == "__main__":
    try:
        sys.exit(main())
    except subprocess.CalledProcessError as e:
        log(f"Command failed ({e.returncode}): {' '.join(e.cmd)}")
        sys.exit(e.returncode or 1)

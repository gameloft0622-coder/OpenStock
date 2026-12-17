# Freefall + AiToEarn on a Windows PC (local Ollama, no API keys)

Two Python launchers that install and run upstream projects. Everything goes under `%USERPROFILE%\ai` (change it with `AI_PC_HOME`).

## Prerequisites (one time)

```powershell
winget install -e --id Python.Python.3.13
winget install -e --id Git.Git
winget install -e --id Ollama.Ollama
winget install -e --id Docker.DockerDesktop   # AiToEarn only; reboot after, enable WSL2
```

## 1. Freefall: voice + screen agent

```powershell
python freefall_pc.py setup                        # clone, venv, pull qwen3-vl:8b, local speech model, smoke test
python freefall_pc.py dry  "open notepad and type hello"   # plans only, injects nothing
python freefall_pc.py live "open notepad and type hello"   # real input, asks to confirm first
python freefall_pc.py voice --live                 # talk to it
python freefall_pc.py doctor
```

- Config: `~/.config/freefall/config.toml` sets planner `ollama:qwen3-vl:8b`, decider `local`, STT `parakeet:v3` (on-device), and no hosted grounder. Nothing leaves the PC.
- **Esc twice** stops everything. Touching the mouse or keyboard pauses it.
- Upstream calls Windows a **preview**, so expect rough edges. An 8B local vision model is much weaker than hosted models: expect misclicks on anything beyond simple tasks. You need about 8 GB of VRAM. If the GPU is smaller, use `FREEFALL_MODEL=qwen3-vl:4b`. With 24 GB or more, try a bigger model.

## 2. AiToEarn: AI drafts, then publishing to many platforms

```powershell
python aitoearn_pc.py setup      # clone, generate JWT/internal secrets, route AI to Ollama (qwen3:8b)
python aitoearn_pc.py up         # docker compose up, then opens http://localhost:8080
python aitoearn_pc.py status     # containers + checks Docker can reach Ollama
python aitoearn_pc.py logs aitoearn-server
python aitoearn_pc.py down
```

- Patches `aitoearn-ai` and `aitoearn-server` `config.yaml` (the originals are kept as `*.yaml.orig`) and writes `.env` with `JWT_SECRET`. Re-running `setup` keeps the same secrets.
- **Local Ollama covers text only** (post drafts, comment replies). Image and video generation (gpt-image, Seedance, Grok video) and the built-in Claude agent need hosted keys or AiToEarn's paid relay. Those features will error until you configure them.
- **Publishing** to Douyin, Xiaohongshu, TikTok, YouTube and the others needs OAuth credentials for each platform. You can either register your own developer apps in `aitoearn-server/config/config.yaml`, or set `AITOEARN_RELAY_KEY` (an aitoearn.ai account) before `setup` to borrow their credentials. Note that the relay sends your tokens through their servers.
- If `status` says Ollama can't be reached from Docker: set the user env var `OLLAMA_HOST=0.0.0.0`, restart Ollama, and allow TCP 11434 on **Private** networks only.

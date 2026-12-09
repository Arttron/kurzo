# Installation by platform

Requirements everywhere: 16 GB of memory, 25 GB of free disk space, internet for the first start (models are downloaded once, then the kit works offline).

| Platform | Status | How |
|---|---|---|
| macOS, Apple Silicon | supported | `Install Local AI Kit.command` from the release folder |
| Linux (systemd, x86_64 or aarch64) | supported | `./install-linux.sh` from the release folder |
| Docker (any host with Docker) | supported | `docker compose -f docker-compose.app.yml up -d` |
| Windows | via Docker Desktop (WSL 2) | same as Docker, see below |

## Linux

`./install-linux.sh` runs as your user. It copies the app to `~/.local/share/local-ai-kit`, installs `uv`, Python 3.12 and the dependencies, installs Ollama (official installer, asks for `sudo`) and Tesseract (apt, dnf, pacman or zypper, `sudo`), downloads the models and registers a systemd **user** service `local-ai-kit`. It enables lingering so the service runs without an open session.

- Logs: `~/.local/share/local-ai-kit/logs/server.log`; control: `systemctl --user status|restart local-ai-kit`.
- An NVIDIA GPU is used by Ollama and by the reranker (CUDA) when present; without a GPU answers are slower.
- Uninstall: `./uninstall-linux.sh`.
- Data directory: `$XDG_DATA_HOME/local-ai-kit` (default `~/.local/share/local-ai-kit`), override with `KIT_DATA_DIR`.

## Docker

```
docker compose -f docker-compose.app.yml up -d
```
Open http://127.0.0.1:8710. The first start downloads about 10 GB of models into the `ollama` and `kit-data` volumes; follow it with `docker compose -f docker-compose.app.yml logs -f kit`. The port is published on `127.0.0.1` only. For an NVIDIA GPU uncomment the `deploy` block of the `ollama` service (needs the NVIDIA Container Toolkit). Without a GPU, containers run on the processor. On a Mac, Docker cannot use the GPU: prefer the native installer there.

Data lives in volumes and survives `docker compose down`; `docker compose down -v` deletes it.

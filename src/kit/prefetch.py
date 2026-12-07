"""Prefetch all external artefacts so the kit runs fully offline."""

import json
import os
import shutil
import subprocess
from pathlib import Path
from typing import Callable, Optional

import urllib.request

TESSDATA_URL = (
    "https://raw.githubusercontent.com/tesseract-ocr/tessdata_{variant}/main/"
    "{lang}.traineddata"
)
TSV_CONFIG = "tessedit_create_tsv 1\ntessedit_pageseg_mode 1\n"


class PrefetchError(RuntimeError):
    """Raised when a prefetch step fails."""


def ollama_models(build) -> list[str]:
    """Return the Ollama model names required by *build* (no duplicates)."""
    from kit import chat

    seen: set[str] = set()
    models: list[str] = []

    if build.enabled("chat"):
        model = build.get("chat.model") or chat.DEFAULT_CHAT_MODEL
        if model not in seen:
            seen.add(model)
            models.append(model)

    if build.enabled("kb"):
        model = build.get("kb.embed_model", "bge-m3")
        if model not in seen:
            seen.add(model)
            models.append(model)

    return models


def ollama_has(model: str, url: str) -> bool:
    """Check whether *model* is already available on the Ollama instance at *url*."""
    try:
        req = urllib.request.Request(f"{url}/api/tags")
        with urllib.request.urlopen(req, timeout=5) as resp:  # type: ignore[arg-type]
            data = json.loads(resp.read().decode())
    except (OSError, json.JSONDecodeError, TimeoutError):
        return False
    names = [m["name"] for m in data.get("models", [])]
    if model in names:
        return True
    # Ollama may append :latest implicitly
    if ":" not in model and f"{model}:latest" in names:
        return True
    return False


def pull_ollama(model: str, url: str, on_progress=None) -> None:
    """Pull *model* from Ollama, calling *on_progress* for status updates."""
    body = json.dumps({"model": model, "stream": True}).encode()
    req = urllib.request.Request(
        f"{url}/api/pull", data=body, headers={"Content-Type": "application/json"}
    )
    with urllib.request.urlopen(req, timeout=3600) as resp:  # type: ignore[arg-type]
        for raw_line in resp:
            line = raw_line.decode().strip()
            if not line:
                continue
            try:
                obj = json.loads(line)
            except json.JSONDecodeError:
                continue
            if "error" in obj:
                raise PrefetchError(obj["error"])
            if on_progress is not None:
                on_progress(
                    obj.get("status"),
                    obj.get("completed"),
                    obj.get("total"),
                )


# ---------------------------------------------------------------------------
# Downloads
# ---------------------------------------------------------------------------

_DownloadFn = Callable[[str, Path], None]


def _download(url: str, dest: Path) -> None:
    """Download *url* to *dest* via a temporary ``.part`` file."""
    part = dest.with_suffix(dest.suffix + ".part")
    urllib.request.urlretrieve(url, str(part), reporthook=lambda *_: None)
    part.rename(dest)


def system_tessdata() -> Optional[Path]:
    """Return the system Tesseract data directory, or ``None``."""
    try:
        r = subprocess.run(
            ["tesseract", "--list-langs"],
            capture_output=True,
            text=True,
            timeout=20,
        )
        first = r.stdout.splitlines()[0]
        # "List of available languages in "/usr/local/share/tessdata/" (3):"
        start = first.find('"')
        end = first.rfind('"')
        if start >= 0 and end > start:
            return Path(first[start + 1 : end])
    except (OSError, IndexError, subprocess.TimeoutExpired):
        pass
    return None


def prefetch_tessdata(
    langs: list[str],
    dest: Path,
    variant: str = "fast",
    download: _DownloadFn = _download,
) -> list[str]:
    """Download Tesseract language data into *dest* and create TSV config."""
    dest.mkdir(parents=True, exist_ok=True)

    # Deduplicate while keeping order; always include 'osd'
    all_langs: list[str] = []
    seen: set[str] = set()
    for lang in langs + ["osd"]:
        if lang not in seen:
            seen.add(lang)
            all_langs.append(lang)

    downloaded: list[str] = []
    for lang in all_langs:
        target = dest / f"{lang}.traineddata"
        if not target.exists():
            url = TESSDATA_URL.format(variant=variant, lang=lang)
            download(url, target)
            downloaded.append(lang)

    # TSV configuration
    tsv_cfg = dest / "configs" / "tsv"
    if not tsv_cfg.exists():
        sys_data = system_tessdata()
        if sys_data is not None:
            sys_cfg = sys_data / "configs"
            if sys_cfg.exists() and sys_cfg.is_dir():
                shutil.copytree(sys_cfg, dest / "configs", dirs_exist_ok=True)
        if not tsv_cfg.exists():
            tsv_cfg.parent.mkdir(parents=True, exist_ok=True)
            tsv_cfg.write_text(TSV_CONFIG, encoding="utf-8")

    return downloaded


def prefetch_reranker(model: str) -> None:
    """Download the reranker model from Hugging Face."""
    from huggingface_hub import snapshot_download

    snapshot_download(repo_id=model)


def prefetch_docling(build) -> None:
    """Pre-download docling models for PDF conversion."""
    from docling.datamodel.base_models import InputFormat

    from kit import convert

    convert.get_converter(build).initialize_pipeline(InputFormat.PDF)


# ---------------------------------------------------------------------------
# Orchestrator
# ---------------------------------------------------------------------------

def _step(results, log, name, fn):
    log(f"... {name}")
    try:
        detail = fn() or "ok"
    except Exception as exc:  # one failed download must not stop the others
        log(f"FAIL {exc}")
        results.append((name, False, str(exc)))
        return
    log(f"OK {detail}")
    results.append((name, True, detail))


def run_prefetch(build, url: str | None = None, log=print) -> list[tuple[str, bool, str]]:
    """Run all prefetch steps and return ``(name, ok, detail)`` rows."""
    # downloads need the network even when the environment says offline
    os.environ.pop("HF_HUB_OFFLINE", None)
    os.environ.pop("TRANSFORMERS_OFFLINE", None)

    from kit import config, convert

    ollama_url = url or config.get_settings().ollama_url
    results: list[tuple[str, bool, str]] = []

    def pull(model):
        if ollama_has(model, ollama_url):
            return "present"
        last = {"status": None, "pct": -10}

        def on_progress(status, completed, total):
            pct = int(completed * 100 / total) if completed is not None and total else None
            if status != last["status"] or (pct is not None and pct >= last["pct"] + 10):
                log(f"    {status}" + (f" {pct}%" if pct is not None else ""))
                last["status"] = status
                if pct is not None:
                    last["pct"] = pct

        pull_ollama(model, ollama_url, on_progress=on_progress)
        return "pulled"

    for model in ollama_models(build):
        _step(results, log, f"ollama {model}", lambda m=model: pull(m))

    if build.enabled("kb.docling.ocr"):
        def tessdata():
            langs = list(build.get("kb.docling.ocr.langs", ["lit", "eng", "rus"]))
            got = prefetch_tessdata(langs, convert.tessdata_dir(), build.get("kb.docling.ocr.tessdata", "fast"))
            return f"downloaded: {', '.join(got)}" if got else "present"
        _step(results, log, "tessdata", tessdata)

    if build.enabled("kb.rerank"):
        model = build.get("kb.rerank.model", "BAAI/bge-reranker-v2-m3")
        _step(results, log, f"reranker {model}", lambda: prefetch_reranker(model) or "ready")

    if build.enabled("kb.docling"):
        _step(results, log, "docling models", lambda: prefetch_docling(build) or "ready")

    return results

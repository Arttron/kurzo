"""Doctor utilities for checking network connectivity."""
import shutil
import socket
import urllib.request
from typing import List, Tuple


def check_no_internet(host: str = '1.1.1.1', port: int = 53, timeout: float = 1.5) -> bool:
    """Return True if a TCP connection to (host, port) fails (no internet), False if it succeeds.

    Uses socket.create_connection with the given timeout.  If it raises OSError
    (for example, due to a network error or no route to host), we interpret that
    as "no internet".
    """
    try:
        with socket.create_connection((host, port), timeout=timeout):
            return False
    except OSError:
        return True


def check_loopback(port: int) -> bool:
    """Return True if a TCP connect to ('127.0.0.1', port) succeeds.

    A connection failure (OSError) indicates the server is not listening.
    """
    try:
        with socket.create_connection(('127.0.0.1', port)):
            return True
    except OSError:
        return False


def run_offline_checks(server_port: int = 8710) -> List[Tuple[str, bool]]:
    """Return a list of (check name, result) tuples for offline checks.

    The checks performed are:
    - "no internet": using :func:`check_no_internet`
    - "server on loopback": using :func:`check_loopback` with the supplied port
    """
    return [
        ('no internet', check_no_internet()),
        ('server on loopback', check_loopback(server_port)),
    ]


def _hf_cached(repo_id: str) -> bool:
    """Return True if *repo_id*'s ``config.json`` is cached locally."""
    try:
        from huggingface_hub import try_to_load_from_cache
    except ImportError:
        return False
    return isinstance(try_to_load_from_cache(repo_id, 'config.json'), str)


def readiness_checks(build, url=None) -> list[tuple[str, bool]]:
    """Return readiness checks for Ollama models, OCR, reranker and docling."""
    if url is None:
        from kit import config

        url = config.get_settings().ollama_url

    checks: list[tuple[str, bool]] = []

    # Ollama running
    try:
        resp = urllib.request.urlopen(f'{url}/api/version', timeout=3)
        checks.append(('ollama running', resp.status == 200))
    except Exception:
        checks.append(('ollama running', False))

    # Ollama models
    from kit import prefetch

    for m in prefetch.ollama_models(build):
        try:
            checks.append((f'ollama model {m}', prefetch.ollama_has(m, url)))
        except Exception:
            checks.append((f'ollama model {m}', False))

    # OCR (Tesseract + tessdata)
    if build.enabled('kb.docling.ocr'):
        try:
            checks.append(('tesseract installed', shutil.which('tesseract') is not None))
        except Exception:
            checks.append(('tesseract installed', False))

        from kit import convert

        for lang in build.get('kb.docling.ocr.langs', ['lit', 'eng', 'rus']):
            try:
                path = convert.tessdata_dir() / f'{lang}.traineddata'
                checks.append((f'tessdata {lang}', path.is_file()))
            except Exception:
                checks.append((f'tessdata {lang}', False))

        try:
            tsv_path = convert.tessdata_dir() / 'configs' / 'tsv'
            checks.append(('tessdata configs', tsv_path.is_file()))
        except Exception:
            checks.append(('tessdata configs', False))

    # Reranker
    if build.enabled('kb.rerank'):
        model = build.get('kb.rerank.model', 'BAAI/bge-reranker-v2-m3')
        try:
            checks.append((f'reranker {model}', _hf_cached(model)))
        except Exception:
            checks.append((f'reranker {model}', False))

    # Docling
    if build.enabled('kb.docling'):
        try:
            checks.append(('docling models', _hf_cached('docling-project/docling-layout-heron')))
        except Exception:
            checks.append(('docling models', False))

    return checks

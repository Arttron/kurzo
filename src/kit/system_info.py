"""System-info endpoint for the Settings screen."""

import importlib.metadata
import json
import subprocess
import urllib.request
from pathlib import Path

from fastapi import APIRouter

from kit import prefetch


PACKAGES = (
    'local-ai-kit', 'fastapi', 'uvicorn', 'numpy',
    'docling', 'sentence-transformers', 'transformers',
    'torch', 'huggingface-hub',
)


def package_versions() -> list[dict]:
    """Return [{'name', 'version'}] for each package in PACKAGES."""
    result: list[dict] = []
    for name in PACKAGES:
        try:
            version = importlib.metadata.version(name)
        except importlib.metadata.PackageNotFoundError:
            version = None
        result.append({'name': name, 'version': version})
    return result


def tesseract_version() -> str | None:
    """Return the first line of ``tesseract --version``, or *None*."""
    try:
        out = subprocess.check_output(
            ['tesseract', '--version'],
            stderr=subprocess.STDOUT,
            timeout=10,
        ).decode(errors='replace')
        first = out.splitlines()[0].strip()
        # "tesseract 5.5.1" etc.
        return first
    except Exception:
        return None


def ollama_info(url: str) -> dict:
    """Return {'version': str|None, 'models': {name: size_bytes}}."""
    result: dict = {'version': None, 'models': {}}
    try:
        # Version
        try:
            req = urllib.request.Request(f'{url}/api/version')
            with urllib.request.urlopen(req, timeout=3) as resp:
                data = json.loads(resp.read().decode())
                result['version'] = data.get('version')
        except Exception:
            pass

        # Models (tags)
        try:
            req = urllib.request.Request(f'{url}/api/tags')
            with urllib.request.urlopen(req, timeout=3) as resp:
                data = json.loads(resp.read().decode())
                models: dict = {}
                for m in data.get('models', []):
                    models[m.get('name', '')] = m.get('size', 0)
                result['models'] = models
        except Exception:
            pass
    except Exception:
        pass
    return result


def hf_repo_sizes() -> dict:
    """Return {repo_id: size_on_disk} from the Hugging Face cache."""
    try:
        from huggingface_hub import scan_cache_dir
        cache = scan_cache_dir()
        sizes: dict = {}
        for repo in cache.repos:
            sizes[repo.repo_id] = repo.size_on_disk
        return sizes
    except Exception:
        return {}


def _model_present(name: str, tags: dict) -> bool:
    """Check whether *name* exists in Ollama tags (with :latest fallback)."""
    if name in tags:
        return True
    if ':' not in name and name + ':latest' in tags:
        return True
    return False


def models(build, url: str) -> list[dict]:
    """Return model rows for the system-info table.

    Each row: {'kind', 'name', 'present': bool, 'size': int|None}
    """
    tags = ollama_info(url).get('models', {})
    hf_sizes = hf_repo_sizes()
    result: list[dict] = []

    # Ollama models (chat / embed)
    embed_model = build.get('kb.embed_model') if build.enabled('kb') else None
    for name in prefetch.ollama_models(build):
        kind = 'embed' if name == embed_model else 'chat'
        present = _model_present(name, tags)
        size = tags.get(name) if present else None
        if present and size is None:
            # Try :latest
            size = tags.get(name + ':latest')
        result.append({'kind': kind, 'name': name, 'present': present, 'size': size})

    # Reranker
    if build.enabled('kb.rerank'):
        name = build.get('kb.rerank.model', 'BAAI/bge-reranker-v2-m3')
        present = name in hf_sizes
        result.append({
            'kind': 'rerank',
            'name': name,
            'present': present,
            'size': hf_sizes.get(name) if present else None,
        })

    # Docling
    if build.enabled('kb.docling'):
        docling_total = sum(
            s for r, s in hf_sizes.items() if r.startswith('docling-project/')
        )
        result.append({
            'kind': 'docling',
            'name': 'docling-project/*',
            'present': docling_total > 0,
            'size': docling_total if docling_total > 0 else None,
        })

    # OCR (tessdata)
    if build.enabled('kb.docling.ocr'):
        from kit import convert
        tessdata = convert.tessdata_dir()
        for lang in build.get('kb.docling.ocr.langs', ['lit', 'eng', 'rus']):
            tfile = tessdata / f'{lang}.traineddata'
            present = tfile.is_file()
            size = tfile.stat().st_size if present else None
            result.append({
                'kind': 'ocr',
                'name': f'tessdata {lang}',
                'present': present,
                'size': size,
            })

    return result


def system_info(build, url: str | None = None) -> dict:
    """Assemble the full system-info payload."""
    if url is None:
        from kit import config
        url = config.get_settings().ollama_url

    try:
        kit_version = importlib.metadata.version('local-ai-kit')
    except importlib.metadata.PackageNotFoundError:
        kit_version = None

    from kit import ask_api

    info = ollama_info(url)

    return {
        'kit_version': kit_version,
        'data_dir': str(ask_api.data_dir()),
        'modules': build.enabled_modules(),
        'ollama': {'url': url, 'version': info['version']},
        'tesseract': tesseract_version(),
        'models': models(build, url),
        'packages': package_versions(),
        'checks': [
            {'name': n, 'ok': ok}
            for n, ok in prefetch_readiness(build, url)
        ],
    }


def prefetch_readiness(build, url: str) -> list[tuple[str, bool]]:
    """Delegate to doctor.readiness_checks."""
    from kit import doctor
    return doctor.readiness_checks(build, url)


def create_system_router(build) -> APIRouter:
    """Create the GET /api/system router."""
    router = APIRouter()

    @router.get('/api/system')
    def get_system():
        return system_info(build)

    return router

# src/kit/providers.py
"""Model providers for chat and embedding roles."""

import json
import os
import tempfile
import threading
import urllib.error
import urllib.parse
import urllib.request
import ipaddress
from pathlib import Path

from kit.ask_api import data_dir
from kit.build_config import BuildConfig
from kit.config import get_settings


# ---------------------------------------------------------------------------
# Constants
# ---------------------------------------------------------------------------

ROLES = ('chat', 'embed')
KINDS = ('ollama', 'vllm', 'sglang', 'openai')
DEFAULT_URLS = {
    'ollama': 'http://127.0.0.1:11434',
    'vllm': 'http://127.0.0.1:8000',
    'sglang': 'http://127.0.0.1:30000',
    'openai': '',
}


# ---------------------------------------------------------------------------
# Errors
# ---------------------------------------------------------------------------

class ProviderError(RuntimeError):
    """Raised when a provider call fails or configuration is invalid."""


# ---------------------------------------------------------------------------
# Storage helpers
# ---------------------------------------------------------------------------

def providers_path() -> Path:
    return data_dir() / 'providers.json'


def key_path(role: str) -> Path:
    return data_dir() / 'secrets' / f'provider-{role}.key'


def save_key(role: str, key: str) -> None:
    p = key_path(role)
    p.parent.mkdir(parents=True, exist_ok=True)
    os.chmod(p.parent, 0o700)
    fd = os.open(str(p), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o600)
    with os.fdopen(fd, 'w') as f:
        f.write(key)
    os.chmod(p, 0o600)
    _cache.clear()


def load_key(role: str) -> str | None:
    try:
        return key_path(role).read_text().strip() or None
    except FileNotFoundError:
        return None


def clear_key(role: str) -> None:
    key_path(role).unlink(missing_ok=True)
    _cache.clear()


# ---------------------------------------------------------------------------
# URL helpers
# ---------------------------------------------------------------------------

def normalize_url(url: str) -> str:
    """Strip whitespace, trailing '/', and trailing '/v1'."""
    url = url.strip().rstrip('/')
    if url.endswith('/v1'):
        url = url[:-3]
    return url


def is_local_url(url: str) -> bool:
    """Return True if *url* points to a local (loopback / private / .local) host."""
    parsed = urllib.parse.urlparse(url)
    hostname = parsed.hostname or ''
    if hostname == 'localhost':
        return True
    if hostname.endswith('.local') or hostname.endswith('.localhost'):
        return True
    try:
        addr = ipaddress.ip_address(hostname)
        if addr.is_loopback or addr.is_private or addr.is_link_local:
            return True
    except ValueError:
        pass
    return False


# ---------------------------------------------------------------------------
# Defaults & validation
# ---------------------------------------------------------------------------

def defaults(build: BuildConfig) -> dict:
    """Return the default provider config for each role."""
    ollama_url = get_settings().ollama_url
    return {
        'chat': {
            'kind': 'ollama',
            'url': ollama_url,
            'model': os.environ.get('KIT_CHAT_MODEL', '').strip() or build.get('chat.model') or 'qwen3:14b',
        },
        'embed': {
            'kind': 'ollama',
            'url': ollama_url,
            'model': build.get('kb.embed_model') or 'bge-m3',
        },
    }


def validate(cfg: dict, build: BuildConfig) -> dict:
    """Validate and clean a provider config dict. Raises ProviderError on bad input."""
    kind = cfg.get('kind')
    url = cfg.get('url')
    model = cfg.get('model')

    if kind not in KINDS:
        raise ProviderError(f"Unknown provider kind: {kind!r}")

    url = normalize_url(str(url))
    if not url.startswith('http://') and not url.startswith('https://'):
        raise ProviderError(f"URL must start with http:// or https://: {url!r}")

    model = str(model).strip()
    if not model:
        raise ProviderError("Model name must not be empty")

    if not build.get('providers.allow_remote', False) and not is_local_url(url):
        raise ProviderError('Remote model servers are disabled in this build')

    allowed_keys = {'kind', 'url', 'model'}
    extra = set(cfg.keys()) - allowed_keys
    if extra:
        raise ProviderError(f"Unknown keys: {', '.join(sorted(extra))}")

    return {'kind': kind, 'url': url, 'model': model}


# ---------------------------------------------------------------------------
# Load / save
# ---------------------------------------------------------------------------

_cache: dict = {}
_lock = threading.Lock()
_active_build = None


def configure(build) -> None:
    """Called by the server: from now on chat/embed calls use the saved providers."""
    global _active_build
    _active_build = build
    _cache.clear()


def active(role: str) -> dict | None:
    """Provider config (with api_key) for *role*, or None when the server did not configure providers."""
    if _active_build is None:
        return None
    return current(_active_build, role)


def load(build: BuildConfig) -> dict:
    """Load saved provider configs, merged over defaults."""
    base = defaults(build)
    try:
        saved = json.loads(providers_path().read_text())
    except (FileNotFoundError, json.JSONDecodeError, OSError):
        saved = {}

    for role in ROLES:
        role_cfg = saved.get(role)
        if not isinstance(role_cfg, dict):
            continue
        try:
            _ = role_cfg['kind'], role_cfg['url'], role_cfg['model']
        except KeyError:
            continue
        base[role].update(role_cfg)

    result = {}
    for role in ROLES:
        cfg = dict(base[role])
        cfg['has_key'] = load_key(role) is not None
        cfg['remote'] = not is_local_url(cfg['url'])
        result[role] = cfg
    return result


def save(build: BuildConfig, role: str, cfg: dict) -> dict:
    """Validate, persist, and invalidate cache for a role config."""
    validated = validate(cfg, build)
    all_cfg = load(build)
    all_cfg[role] = validated
    # Strip runtime-added fields before writing
    writeable = {}
    for r in ROLES:
        writeable[r] = {
            'kind': all_cfg[r]['kind'],
            'url': all_cfg[r]['url'],
            'model': all_cfg[r]['model'],
        }
    providers_path().parent.mkdir(parents=True, exist_ok=True)
    tmp = providers_path().with_suffix('.tmp')
    fd = os.open(str(tmp), os.O_WRONLY | os.O_CREAT | os.O_TRUNC, 0o644)
    with os.fdopen(fd, 'w') as f:
        json.dump(writeable, f)
    os.replace(str(tmp), str(providers_path()))
    _cache.clear()
    return validated


def current(build: BuildConfig, role: str) -> dict:
    """Return the live config for *role*, including the API key (cached)."""
    with _lock:
        if role not in _cache:
            cfg = dict(load(build)[role])
            if cfg['remote'] and not build.get('providers.allow_remote', False):
                # saved earlier, but this build does not allow remote servers
                raise ProviderError('Remote model servers are disabled in this build')
            api_key = load_key(role)
            cfg['api_key'] = api_key
            _cache[role] = cfg
        return dict(_cache[role])


# ---------------------------------------------------------------------------
# Clients
# ---------------------------------------------------------------------------

def stream_chat(cfg: dict, messages: list[dict], timeout: float = 300.0,
                temperature: float = 0.2):
    """Stream chat completions, yielding text pieces."""
    kind = cfg['kind']
    url = cfg['url']
    model = cfg['model']
    api_key = cfg.get('api_key')

    if kind == 'ollama':
        endpoint = f"{url}/api/chat"
        body = {
            'model': model,
            'stream': True,
            'options': {'temperature': temperature},
            'messages': messages,
        }
        if model.startswith('qwen3'):
            body['think'] = False
    else:
        endpoint = f"{url}/v1/chat/completions"
        body = {
            'model': model,
            'messages': messages,
            'stream': True,
            'temperature': temperature,
        }
        if kind in ('vllm', 'sglang') and 'qwen3' in model.lower():
            body['chat_template_kwargs'] = {'enable_thinking': False}

    payload = json.dumps(body).encode()
    headers = {'Content-Type': 'application/json', 'Accept': '*/*'}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'

    req = urllib.request.Request(endpoint, data=payload, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # type: ignore[arg-type]
            if kind == 'ollama':
                for raw_line in resp:
                    line = raw_line.decode().strip()
                    if not line:
                        continue
                    obj = json.loads(line)
                    if 'error' in obj:
                        raise ProviderError(obj['error'])
                    content = obj.get('message', {}).get('content', '')
                    if isinstance(content, str) and content:
                        yield content
                    if obj.get('done') is True:
                        return
            else:
                for raw_line in resp:
                    line = raw_line.decode().strip()
                    if not line or not line.startswith('data:'):
                        continue
                    payload_str = line[5:]
                    if payload_str.strip() == '[DONE]':
                        return
                    obj = json.loads(payload_str)
                    if 'error' in obj:
                        raise ProviderError(obj['error'])
                    content = obj.get('choices', [{}])[0].get('delta', {}).get('content')
                    if content:
                        yield content
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            raise ProviderError(f"{url}: HTTP {exc.code} {exc.reason}") from exc
        raise ProviderError(f"{url}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProviderError(f"{url}: bad response: {exc}") from exc


def embed(cfg: dict, texts: list[str], timeout: float = 120.0,
          batch_size: int = 32) -> list[list[float]]:
    """Return embedding vectors for *texts*."""
    if not texts:
        return []

    kind = cfg['kind']
    url = cfg['url']
    model = cfg['model']
    api_key = cfg.get('api_key')

    result: list[list[float]] = []

    for start in range(0, len(texts), batch_size):
        batch = texts[start:start + batch_size]
        body = {'model': model, 'input': batch}

        if kind == 'ollama':
            endpoint = f"{url}/api/embed"
        else:
            endpoint = f"{url}/v1/embeddings"

        payload = json.dumps(body).encode()
        headers = {'Content-Type': 'application/json'}
        if api_key:
            headers['Authorization'] = f'Bearer {api_key}'

        req = urllib.request.Request(endpoint, data=payload, headers=headers)

        try:
            with urllib.request.urlopen(req, timeout=timeout) as resp:  # type: ignore[arg-type]
                data = json.loads(resp.read().decode())
        except (urllib.error.URLError, TimeoutError, OSError) as exc:
            if isinstance(exc, urllib.error.HTTPError):
                raise ProviderError(f"{url}: HTTP {exc.code} {exc.reason}") from exc
            raise ProviderError(f"{url}: {exc}") from exc
        except json.JSONDecodeError as exc:
            raise ProviderError(f"{url}: bad response: {exc}") from exc

        try:
            if kind == 'ollama':
                embeddings = data['embeddings']
            else:
                items = sorted(data['data'], key=lambda d: d['index'])
                embeddings = [item['embedding'] for item in items]
        except (KeyError, TypeError) as exc:
            raise ProviderError(f"{url}: bad response: {exc}") from exc

        if len(embeddings) != len(batch):
            raise ProviderError(
                f"expected {len(batch)} embeddings but got {len(embeddings)}"
            )

        result.extend(embeddings)

    return result


def list_models(cfg: dict, timeout: float = 5.0) -> list[str]:
    """List available model names for the given provider config."""
    kind = cfg['kind']
    url = cfg['url']
    api_key = cfg.get('api_key')

    if kind == 'ollama':
        endpoint = f"{url}/api/tags"
    else:
        endpoint = f"{url}/v1/models"

    headers: dict[str, str] = {}
    if api_key:
        headers['Authorization'] = f'Bearer {api_key}'

    req = urllib.request.Request(endpoint, headers=headers)

    try:
        with urllib.request.urlopen(req, timeout=timeout) as resp:  # type: ignore[arg-type]
            data = json.loads(resp.read().decode())
        if kind == 'ollama':
            return [m['name'] for m in data.get('models', [])]
        else:
            return [d['id'] for d in data.get('data', [])]
    except (urllib.error.URLError, TimeoutError, OSError) as exc:
        if isinstance(exc, urllib.error.HTTPError):
            raise ProviderError(f"{url}: HTTP {exc.code} {exc.reason}") from exc
        raise ProviderError(f"{url}: {exc}") from exc
    except json.JSONDecodeError as exc:
        raise ProviderError(f"{url}: bad response: {exc}") from exc

"""Per-platform default locations (macOS, Linux, Windows)."""

import os
import sys
from pathlib import Path

APP_DIR_NAME = 'LocalAIKit'


def default_data_dir(platform: str | None = None, env: dict | None = None, home: Path | None = None) -> Path:
    platform = platform or sys.platform
    env = os.environ if env is None else env
    home = home or Path.home()
    if platform == 'darwin':
        return home / 'Library' / 'Application Support' / APP_DIR_NAME
    if platform.startswith('win'):
        base = env.get('LOCALAPPDATA') or str(home / 'AppData' / 'Local')
        return Path(base) / APP_DIR_NAME
    base = env.get('XDG_DATA_HOME') or str(home / '.local' / 'share')
    return Path(base) / 'local-ai-kit'


def pick_torch_device(torch) -> str:
    """Best available device: CUDA (Linux/Windows GPU), MPS (Apple Silicon) or CPU."""
    if torch.cuda.is_available():
        return 'cuda'
    mps = getattr(torch.backends, 'mps', None)
    if mps is not None and mps.is_available():
        return 'mps'
    return 'cpu'

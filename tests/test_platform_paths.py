from pathlib import Path
from types import SimpleNamespace

from kit.platform_paths import default_data_dir, pick_torch_device

HOME = Path('/home/u')


def test_macos_path():
    assert default_data_dir('darwin', {}, HOME) == HOME / 'Library' / 'Application Support' / 'LocalAIKit'


def test_linux_default_and_xdg():
    assert default_data_dir('linux', {}, HOME) == HOME / '.local' / 'share' / 'local-ai-kit'
    assert default_data_dir('linux', {'XDG_DATA_HOME': '/x'}, HOME) == Path('/x/local-ai-kit')


def test_windows_localappdata_and_fallback():
    assert default_data_dir('win32', {'LOCALAPPDATA': 'C:/L'}, HOME) == Path('C:/L/LocalAIKit')
    assert default_data_dir('win32', {}, HOME) == HOME / 'AppData' / 'Local' / 'LocalAIKit'


def _torch(cuda=False, mps=None):
    backends = SimpleNamespace() if mps is None else SimpleNamespace(mps=SimpleNamespace(is_available=lambda: mps))
    return SimpleNamespace(cuda=SimpleNamespace(is_available=lambda: cuda), backends=backends)


def test_device_choice():
    assert pick_torch_device(_torch(cuda=True, mps=True)) == 'cuda'
    assert pick_torch_device(_torch(mps=True)) == 'mps'
    assert pick_torch_device(_torch(mps=False)) == 'cpu'
    assert pick_torch_device(_torch()) == 'cpu'

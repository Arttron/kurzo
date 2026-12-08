"""Tests for CLI prefetch subcommand and doctor (non-offline) behaviour."""
from kit.cli import main


# -----------------------------------------------------------------------
# prefetch subcommand
# -----------------------------------------------------------------------

def test_cli_prefetch_mixed_results(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.run_prefetch',
        lambda *a, **kw: [('a', True, 'ok'), ('b', False, 'err')],
    )
    ret = main(['prefetch'])
    out = capsys.readouterr().out
    assert ret == 1
    assert 'FAIL b err' in out
    assert 'PASS a ok' in out


def test_cli_prefetch_all_ok(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.run_prefetch',
        lambda *a, **kw: [('a', True, 'ok')],
    )
    ret = main(['prefetch'])
    assert ret == 0
    assert 'PASS a ok' in capsys.readouterr().out


# -----------------------------------------------------------------------
# doctor (non-offline) — uses readiness_checks
# -----------------------------------------------------------------------

def test_cli_doctor_readiness_all_pass(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.readiness_checks',
        lambda *a, **kw: [('ollama running', True), ('ollama model x', True)],
    )
    ret = main(['doctor'])
    assert ret == 0
    assert 'PASS ollama running' in capsys.readouterr().out


def test_cli_doctor_readiness_failure(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.readiness_checks',
        lambda *a, **kw: [('ollama running', False)],
    )
    ret = main(['doctor'])
    assert ret == 1
    assert 'FAIL ollama running' in capsys.readouterr().out


# -----------------------------------------------------------------------
# doctor --offline — keeps old behaviour AND appends readiness_checks
# -----------------------------------------------------------------------

def test_cli_doctor_offline_with_readiness(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.run_offline_checks',
        lambda: [('no internet', True)],
    )
    monkeypatch.setattr(
        'kit.cli.readiness_checks',
        lambda *a, **kw: [('ollama running', True)],
    )
    ret = main(['doctor', '--offline'])
    out = capsys.readouterr().out
    assert ret == 0
    assert 'PASS no internet' in out
    assert 'PASS ollama running' in out


def test_cli_doctor_offline_readiness_failure(monkeypatch, capsys):
    monkeypatch.setattr(
        'kit.cli.run_offline_checks',
        lambda: [('no internet', True)],
    )
    monkeypatch.setattr(
        'kit.cli.readiness_checks',
        lambda *a, **kw: [('ollama running', False)],
    )
    ret = main(['doctor', '--offline'])
    assert ret == 1

import pytest
from unittest.mock import MagicMock

from kit.doctor import check_no_internet, check_loopback, run_offline_checks
from kit.cli import main

class DummyConn:
    def __enter__(self):
        return self
    def __exit__(self, exc_type, exc, tb):
        return False
    def close(self):
        pass

# a) when socket.create_connection raises OSError

def test_check_no_internet_offline(monkeypatch):
    monkeypatch.setattr('socket.create_connection', lambda *args, **kwargs: (_ for _ in ()).throw(OSError()))
    assert check_no_internet() is True
    assert check_loopback(80) is False

# b) when socket.create_connection returns a dummy connection

def test_check_no_internet_online(monkeypatch):
    monkeypatch.setattr('socket.create_connection', lambda *args, **kwargs: DummyConn())
    assert check_no_internet() is False
    assert check_loopback(80) is True

# Test CLI main for offline checks

def test_cli_offline_success(monkeypatch):
    monkeypatch.setattr('kit.cli.run_offline_checks', lambda: [('a', True)])
    # readiness depends on the machine (models, tessdata): keep the test host-independent
    monkeypatch.setattr('kit.cli.readiness_checks', lambda build: [('b', True)])
    assert main(['doctor', '--offline']) == 0

def test_cli_offline_failure(monkeypatch):
    monkeypatch.setattr('kit.cli.run_offline_checks', lambda: [('a', False)])
    assert main(['doctor', '--offline']) == 1



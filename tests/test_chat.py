# tests/test_chat.py
"""Tests for kit.chat — no real network calls."""

import json
from unittest.mock import MagicMock

import pytest

from kit.chat import (
    NO_ANSWER,
    ChatError,
    Excerpt,
    build_messages,
    discrepancy_excerpts,
    stream_answer,
)


class _FakeResp:
    """Iterable-over-bytes context-manager that records nothing."""

    def __init__(self, lines: list[bytes]):
        self._lines = lines

    def __enter__(self):
        return iter(self._lines)

    def __exit__(self, *a):
        pass


class TestStreamAnswer:

    def test_basic_stream(self, monkeypatch):
        """Chunks are joined; request hits correct URL with correct body."""
        captured = {}

        def fake_urlopen(req, timeout):
            captured["url"] = req.full_url
            captured["body"] = json.loads(req.data.decode())
            lines = [
                json.dumps({"message": {"content": "Sveiki"}, "done": False}).encode()
                + b"\n",
                json.dumps({"message": {"content": " [1]"}, "done": False}).encode()
                + b"\n",
                json.dumps({"message": {"content": ""}, "done": True}).encode() + b"\n",
            ]
            return _FakeResp(lines)

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)

        pieces = list(
            stream_answer(
                "Kas?",
                [Excerpt(1, "a.pdf · p.1", "tekstas")],
                url="http://x:1",
            )
        )
        assert "".join(pieces) == "Sveiki [1]"
        assert captured["url"] == "http://x:1/api/chat"
        body = captured["body"]
        assert body["model"] == "qwen3:14b"
        assert body["stream"] is True
        assert body["think"] is False

    def test_user_message_shape(self, monkeypatch):
        """User message contains excerpt listing and the question."""
        def fake_urlopen(req, timeout):
            body = json.loads(req.data.decode())
            user_msg = body["messages"][1]["content"]
            assert "[1] a.pdf · p.1: tekstas" in user_msg
            assert "Klausimas: Kas?" in user_msg
            lines = [
                json.dumps({"message": {"content": "OK"}, "done": True}).encode()
                + b"\n",
            ]
            return _FakeResp(lines)

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)
        list(
            stream_answer(
                "Kas?",
                [Excerpt(1, "a.pdf · p.1", "tekstas")],
                url="http://x:1",
            )
        )

    def test_empty_excerpts_no_network(self, monkeypatch):
        """No excerpts → yields NO_ANSWER, no urlopen call."""
        call_count = 0

        def fake_urlopen(*a, **kw):
            nonlocal call_count
            call_count += 1
            raise RuntimeError("should not be called")

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)
        result = list(stream_answer("Kas?", [], url="http://x:1"))
        assert result == [NO_ANSWER]
        assert call_count == 0

    def test_custom_model_no_think(self, monkeypatch):
        """KIT_CHAT_MODEL='gemma3:12b' → body uses that model, no 'think' key."""
        captured = {}

        def fake_urlopen(req, timeout):
            captured["body"] = json.loads(req.data.decode())
            lines = [
                json.dumps({"message": {"content": "OK"}, "done": True}).encode()
                + b"\n",
            ]
            return _FakeResp(lines)

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)
        monkeypatch.setenv("KIT_CHAT_MODEL", "gemma3:12b")

        list(
            stream_answer(
                "Kas?",
                [Excerpt(1, "a.pdf · p.1", "tekstas")],
                url="http://x:1",
            )
        )
        assert captured["body"]["model"] == "gemma3:12b"
        assert "think" not in captured["body"]

    def test_error_in_stream_raises_chat_error(self, monkeypatch):
        """A streamed {'error': …} object raises ChatError."""

        def fake_urlopen(req, timeout):
            lines = [
                json.dumps({"error": "model not found"}).encode() + b"\n",
            ]
            return _FakeResp(lines)

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)
        with pytest.raises(ChatError, match="model not found"):
            list(
                stream_answer(
                    "Kas?",
                    [Excerpt(1, "a.pdf · p.1", "tekstas")],
                    url="http://x:1",
                )
            )

    def test_urlopen_error_raises_chat_error(self, monkeypatch):
        """urllib.error.URLError wraps to ChatError with the URL."""
        import urllib.error

        def fake_urlopen(req, timeout):
            raise urllib.error.URLError("conn refused")

        monkeypatch.setattr("kit.chat.urllib.request.urlopen", fake_urlopen)
        with pytest.raises(ChatError, match="http://x:1"):
            list(
                stream_answer(
                    "Kas?",
                    [Excerpt(1, "a.pdf · p.1", "tekstas")],
                    url="http://x:1",
                )
            )


class TestDiscrepancyExcerpts:

    def test_three_excerpts(self):
        run = {
            "results": [
                {
                    "order_no": "UZS-2026-118",
                    "status": "discrepancy",
                    "discrepancies": [
                        {
                            "kind": "amount_mismatch",
                            "line": "Montavimo darbai",
                            "expected": "800.00",
                            "actual": "1000.00",
                            "difference": "200.00",
                            "expected_source": "aktas_118.pdf · p.1",
                            "actual_source": "saskaita_118.pdf · p.1",
                            "message": "",
                        }
                    ],
                }
            ]
        }
        excerpts = discrepancy_excerpts(run)
        assert len(excerpts) == 3
        assert excerpts[0].n == 1
        assert excerpts[0].source == "aktas_118.pdf · p.1"
        assert excerpts[1].n == 2
        assert excerpts[1].source == "saskaita_118.pdf · p.1"
        assert excerpts[2].n == 3
        assert excerpts[2].source == "Suderinimas · UZS-2026-118"
        assert "skirtumas 200,00" in excerpts[2].text

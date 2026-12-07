"""Tests for kit.chunking."""

import pytest
from kit.chunking import Chunk, HEADING_RE, chunk_text, chunk_table


# ── (a) Three Lithuanian sections yield one chunk per heading ──────────────

def test_lithuanian_sections_one_chunk_per_heading():
    text = (
        "Skyrius I. Bendrosios nuostatos\n"
        "Tai yra bendrosios nuostatos.\n"
        "\n"
        "Straipsnis 1. Sąvokos\n"
        "Čia apibrėžiamos sąvokos.\n"
        "\n"
        "3.1. Šalys susitaria\n"
        "Šalys susitaria dėl šių punktų."
    )
    chunks = chunk_text(text, "doc.pdf")
    assert len(chunks) == 3
    assert chunks[0].heading == "Skyrius I. Bendrosios nuostatos"
    assert chunks[1].heading == "Straipsnis 1. Sąvokos"
    assert chunks[2].heading == "3.1. Šalys susitaria"


# ── (b) Text before the first heading becomes a chunk with heading '' ──────

def test_preamble_before_first_heading():
    text = "Preamblio tekstas be antraštės.\n\nSkyrius I. Pradžia\nTurinys."
    chunks = chunk_text(text, "doc.pdf")
    assert len(chunks) == 2
    assert chunks[0].heading == ""
    assert "Preamblio tekstas" in chunks[0].text
    assert chunks[1].heading == "Skyrius I. Pradžia"


# ── (c) Long body of 5 paragraphs under one heading splits into >= 3 chunks ─

def test_long_body_splits_into_multiple_chunks():
    para = "a" * 498 + " " + "b"  # ~500 chars per paragraph
    text = "Skyrius I. Ilgas\n\n" + "\n\n".join([para] * 5)
    chunks = chunk_text(text, "doc.pdf", max_chars=1200)
    assert len(chunks) >= 3
    for c in chunks:
        assert len(c.text) <= 1200
        assert c.heading == "Skyrius I. Ilgas"


# ── (d) Single 3000-char word-separated paragraph hard-splits correctly ────

def test_single_long_paragraph_hard_split():
    words = ["word"] * 500  # ~3000 chars
    paragraph = " ".join(words)
    chunks = chunk_text(paragraph, "doc.pdf", max_chars=1200)
    for c in chunks:
        assert len(c.text) <= 1200
    joined = " ".join(t for c in chunks for t in c.text.split())
    assert joined == paragraph


# ── (e) Source field with and without page ─────────────────────────────────

def test_source_with_page():
    chunks = chunk_text("Skyrius I. Test\nTurinys.", "doc.pdf", page=3)
    assert chunks[0].source == "doc.pdf · p.3"


def test_source_without_page():
    chunks = chunk_text("Skyrius I. Test\nTurinys.", "doc.pdf")
    assert chunks[0].source == "doc.pdf"


# ── (f) chunk_table produces correct chunks and sources ────────────────────

def test_chunk_table():
    rows = [
        ["Pozicija", "Kiekis", "Suma"],
        ["Montavimo darbai", 8, 800],
        [None, None, None],
        ["Medžiagos", 1, 1500],
    ]
    chunks = chunk_table(rows, "u.xlsx", sheet="Užsakymai")
    assert len(chunks) == 2
    assert chunks[0].text == "Pozicija: Montavimo darbai; Kiekis: 8; Suma: 800"
    assert chunks[0].source == "u.xlsx · Užsakymai · row 2"
    assert chunks[1].source.endswith("row 4")


# ── (g) Empty text gives [] ────────────────────────────────────────────────

def test_empty_text():
    assert chunk_text("", "doc.pdf") == []
    assert chunk_text("   \n  \n  ", "doc.pdf") == []

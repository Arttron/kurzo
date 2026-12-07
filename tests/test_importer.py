"""Tests for kit.importer."""

from pathlib import Path

import docx
import pytest

from kit.importer import extract_chunks

DEMO = Path(__file__).resolve().parent.parent / 'demo'


def test_pdf():
    chunks = extract_chunks(DEMO / 'aktas_118.pdf')
    assert chunks
    for c in chunks:
        assert c.source == 'aktas_118.pdf · p.1'
    assert any('Montavimo darbai' in c.text for c in chunks)


def test_xlsx():
    chunks = extract_chunks(DEMO / 'uzsakymai.xlsx')
    assert len(chunks) == 3
    assert chunks[0].source == 'uzsakymai.xlsx · Užsakymai · row 2'
    assert 'Pozicija: Montavimo darbai' in chunks[0].text


def test_docx(tmp_path):
    docx_path = tmp_path / 'x.docx'
    doc = docx.Document()
    doc.add_heading('Straipsnis 1. Sąvokos', level=1)
    doc.add_paragraph('Tekstas apie sąvokas.')
    table = doc.add_table(rows=2, cols=2)
    table.rows[0].cells[0].text = 'Pavadinimas'
    table.rows[0].cells[1].text = 'Kiekis'
    table.rows[1].cells[0].text = 'Varžtai'
    table.rows[1].cells[1].text = '10'
    doc.save(str(docx_path))

    chunks = extract_chunks(docx_path)
    assert any('Tekstas apie sąvokas.' in c.text for c in chunks)
    assert any(
        c.text == 'Pavadinimas: Varžtai; Kiekis: 10'
        and c.source == 'x.docx · table 1 · row 2'
        for c in chunks
    )


def test_csv(tmp_path):
    csv_path = tmp_path / 'k.csv'
    csv_path.write_text('Pozicija;Kiekis\nVaržtai;10\n', encoding='utf-8')

    chunks = extract_chunks(csv_path)
    assert len(chunks) == 1
    assert chunks[0].text == 'Pozicija: Varžtai; Kiekis: 10'
    assert chunks[0].source == 'k.csv · row 2'


def test_unsupported(tmp_path):
    txt_path = tmp_path / 'notes.txt'
    txt_path.write_text('some notes')
    with pytest.raises(ValueError):
        extract_chunks(txt_path)

"""Tests for kit.convert."""

from pathlib import Path

import csv
import docx
import openpyxl
import pytest
import reportlab
from reportlab.pdfgen import canvas

from kit.build_config import BuildConfig
from kit.chunking import chunk_markdown
from kit.convert import to_markdown, docling_available


def _build_no_docling():
    """Return a BuildConfig with docling disabled."""
    return BuildConfig({'modules': {'kb': {'docling': {'enabled': False}}}})


class TestTextFiles:
    def test_md(self, tmp_path):
        p = tmp_path / 'readme.md'
        p.write_text('# Hello\n\nWorld\n')
        assert to_markdown(p, _build_no_docling()) == '# Hello\n\nWorld\n'

    def test_txt(self, tmp_path):
        p = tmp_path / 'notes.txt'
        p.write_text('some notes here')
        assert to_markdown(p, _build_no_docling()) == 'some notes here'


class TestUnsupported:
    def test_exe_raises(self, tmp_path):
        p = tmp_path / 'program.exe'
        p.write_bytes(b'\x00')
        with pytest.raises(ValueError, match='Unsupported file type'):
            to_markdown(p, _build_no_docling())


class TestCsvFallback:
    def test_csv_markdown_table(self, tmp_path):
        p = tmp_path / 'prices.csv'
        with open(p, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['Prekė', 'Kaina'])
            w.writerow(['Varžtai', '1.50'])
        md = to_markdown(p, _build_no_docling())
        assert '| Prekė | Kaina |' in md
        assert '| --- | --- |' in md


class TestXlsxFallback:
    def test_xlsx_sheet_heading_and_row(self, tmp_path):
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.title = 'Kainos'
        ws.append(['Prekė', 'Kaina'])
        ws.append(['Varžtai', '1.50'])
        p = tmp_path / 'k.xlsx'
        wb.save(str(p))
        wb.close()

        md = to_markdown(p, _build_no_docling())
        assert '## Kainos' in md
        assert '| Varžtai' in md


class TestDocxFallback:
    def test_docx_heading_paragraph_table(self, tmp_path):
        p = tmp_path / 's.docx'
        doc = docx.Document()
        doc.add_heading('Skyrius', level=1)
        doc.add_paragraph('Tekstas po antrašte.')
        table = doc.add_table(rows=2, cols=2)
        table.rows[0].cells[0].text = 'A'
        table.rows[0].cells[1].text = 'B'
        table.rows[1].cells[0].text = '1'
        table.rows[1].cells[1].text = '2'
        doc.save(str(p))

        md = to_markdown(p, _build_no_docling())
        assert '# Skyrius' in md
        assert 'Tekstas po antrašte.' in md
        assert '## table 1' in md


class TestPdfFallback:
    def test_two_page_pdf(self, tmp_path):
        p = tmp_path / 'two.pdf'
        c = canvas.Canvas(str(p))
        c.drawString(72, 750, 'Pirmas puslapis')
        c.showPage()
        c.drawString(72, 750, 'Antras puslapis')
        c.showPage()
        c.save()

        md = to_markdown(p, _build_no_docling())
        assert '<!-- page 1 -->' in md
        assert '<!-- page 2 -->' in md
        assert 'Pirmas puslapis' in md
        assert 'Antras puslapis' in md


class TestImageWithoutDocling:
    def test_png_raises(self, tmp_path):
        p = tmp_path / 'img.png'
        # Minimal 1x1 PNG
        p.write_bytes(
            b'\x89PNG\r\n\x1a\n'
            b'\x00\x00\x00\rIHDR\x00\x00\x00\x01\x00\x00\x00\x01'
            b'\x08\x02\x00\x00\x00\x90wS\xde'
            b'\x00\x00\x00\x0cIDATx\x9cc\x00\x01\x00\x01\x00\x01'
            b'\x00\x9e\x1f\x8b\x00\x00\x00\x00IEND\xaeB`\x82'
        )
        with pytest.raises(ValueError, match='docling'):
            to_markdown(p, _build_no_docling())


class TestChunkMarkdownIntegration:
    def test_csv_chunks_via_markdown(self, tmp_path):
        p = tmp_path / 'data.csv'
        with open(p, 'w', encoding='utf-8-sig', newline='') as f:
            w = csv.writer(f)
            w.writerow(['Pavadinimas', 'Kiekis'])
            w.writerow(['Stulpai', '5'])
            w.writerow(['Plokštės', '3'])
        md = to_markdown(p, _build_no_docling())
        chunks = chunk_markdown(md, doc='data.csv')
        assert len(chunks) >= 1
        assert any('Stulpai' in c.text for c in chunks)

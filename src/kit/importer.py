"""File importer that extracts chunks from various document formats."""

from pathlib import Path

import csv
import docx
import openpyxl

from kit.chunking import Chunk, chunk_text, chunk_table
from kit.extract_pdf import _pdf_pages


def extract_chunks(path: str | Path) -> list[Chunk]:
    """Extract chunks from a file based on its suffix."""
    p = Path(path)
    suffix = p.suffix.lower()

    if suffix == '.pdf':
        return _extract_pdf(p)
    elif suffix == '.docx':
        return _extract_docx(p)
    elif suffix == '.xlsx':
        return _extract_xlsx(p)
    elif suffix == '.csv':
        return _extract_csv(p)
    else:
        raise ValueError(f'Unsupported file type: {suffix}')


def _extract_pdf(p: Path) -> list[Chunk]:
    results: list[Chunk] = []
    for i, text in enumerate(_pdf_pages(p), start=1):
        results.extend(chunk_text(text, doc=p.name, page=i))
    return results


def _extract_docx(p: Path) -> list[Chunk]:
    d = docx.Document(str(p))

    lines = []
    for para in d.paragraphs:
        if not para.text.strip():
            continue
        if para.style.name.startswith('Heading'):
            lines.append(f'# {para.text}')
        else:
            lines.append(para.text)

    text = '\n\n'.join(lines)
    results = chunk_text(text, doc=p.name)

    for k, table in enumerate(d.tables, start=1):
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        results.extend(chunk_table(rows, doc=p.name, sheet=f'table {k}'))

    return results


def _extract_xlsx(p: Path) -> list[Chunk]:
    results: list[Chunk] = []
    wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
    try:
        for ws in wb.worksheets:
            rows = [list(r) for r in ws.iter_rows(values_only=True)]
            results.extend(chunk_table(rows, doc=p.name, sheet=ws.title))
    finally:
        wb.close()
    return results


def _extract_csv(p: Path) -> list[Chunk]:
    with open(p, encoding='utf-8-sig') as f:
        sample = f.read(4096)
    try:
        dialect = csv.Sniffer().sniff(sample, delimiters=',;\t')
    except csv.Error:
        dialect = None

    with open(p, encoding='utf-8-sig') as f:
        if dialect is not None:
            rows = list(csv.reader(f, dialect=dialect))
        else:
            rows = list(csv.reader(f, delimiter=';'))
    return chunk_table(rows, doc=p.name)

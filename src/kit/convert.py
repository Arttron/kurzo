"""Convert documents to Markdown (docling + Tesseract when available, a plain fallback otherwise)."""

import importlib.util
import logging
import os
import threading
from pathlib import Path

log = logging.getLogger(__name__)

SUPPORTED = (
    '.md', '.txt', '.pdf', '.docx', '.xlsx', '.csv',
    '.png', '.jpg', '.jpeg', '.tif', '.tiff',
)
IMAGE_SUFFIXES = ('.png', '.jpg', '.jpeg', '.tif', '.tiff')

# Cache: (ocr, tuple(langs), force_full_page, tables) -> DocumentConverter
_converter_cache: dict = {}
# docling and the reranker both import transformers; importing it from two
# threads at once fails ("cannot import name ..."), so imports are serialized.
_import_lock = threading.Lock()


def preload(build=None) -> None:
    """Import docling ahead of time (called from the warm-up thread)."""
    from kit.build_config import BuildConfig

    build = build or BuildConfig()
    if not (build.enabled('kb.docling') and docling_available()):
        return
    with _import_lock:
        import docling.document_converter  # noqa: F401
        import docling.models.inference_engines.object_detection.transformers_engine  # noqa: F401
        from transformers import AutoImageProcessor, AutoModelForObjectDetection  # noqa: F401


def preload_imports(build=None) -> None:
    """Import docling/transformers and sentence-transformers once, before the server takes requests.

    Request threads, folder watchers and the warm-up thread all import them lazily; doing that
    from several threads at once fails with "cannot import name ...". Called synchronously at startup.
    """
    from kit.build_config import BuildConfig

    build = build or BuildConfig()
    preload(build)
    if build.enabled('kb.rerank') and importlib.util.find_spec('sentence_transformers') is not None:
        with _import_lock:
            import sentence_transformers  # noqa: F401


def tessdata_dir() -> Path:
    from kit.ask_api import data_dir
    return data_dir() / 'tessdata'


def docling_available() -> bool:
    return importlib.util.find_spec('docling') is not None


def to_markdown(path, build=None):
    """Convert *path* to markdown text.

    If *build* is given and docling is enabled and available, docling is used
    for PDF, DOCX, XLSX and images.  Otherwise the plain fallback is used.
    """
    from kit.build_config import BuildConfig

    build = build or BuildConfig()
    p = Path(path)
    suffix = p.suffix.lower()

    if suffix not in SUPPORTED:
        raise ValueError(f'Unsupported file type: {suffix}')

    if suffix in ('.md', '.txt'):
        return p.read_text(encoding='utf-8', errors='replace')

    # Try docling for PDF / DOCX / XLSX / images
    docling_formats = ('.pdf', '.docx', '.xlsx') + IMAGE_SUFFIXES
    if (
        suffix in docling_formats
        and build.enabled('kb.docling')
        and docling_available()
    ):
        try:
            return _docling_markdown(p, build)
        except Exception as exc:
            # A broken OCR setup or an unusual file must not block indexing:
            # PDF/DOCX/XLSX still have a plain reader, images do not.
            if suffix in IMAGE_SUFFIXES:
                raise ValueError(f'Image conversion failed: {exc}') from exc
            log.warning('docling failed for %s, using the plain reader: %s', p.name, exc)

    # Images without docling are not supported
    if suffix in IMAGE_SUFFIXES:
        raise ValueError('Images need the docling module with OCR')

    return _fallback_markdown(p)


# ---------------------------------------------------------------------------
# Fallback path
# ---------------------------------------------------------------------------

def _fallback_markdown(p: Path) -> str:
    suffix = p.suffix.lower()

    if suffix == '.pdf':
        return _fallback_pdf(p)
    if suffix == '.docx':
        return _fallback_docx(p)
    if suffix == '.xlsx':
        return _fallback_xlsx(p)
    if suffix == '.csv':
        return _fallback_csv(p)

    raise ValueError(f'Unsupported file type: {suffix}')


def _fallback_pdf(p: Path) -> str:
    from kit.extract_pdf import _pdf_pages

    pages = _pdf_pages(p)
    parts = []
    for n, text in enumerate(pages, start=1):
        parts.append(f'<!-- page {n} -->\n{text.strip()}')
    return '\n\n'.join(parts)


def _fallback_docx(p: Path) -> str:
    import docx

    d = docx.Document(str(p))
    blocks: list[str] = []

    for para in d.paragraphs:
        if not para.text.strip():
            continue
        if para.style.name.startswith('Heading'):
            blocks.append(f'# {para.text}')
        else:
            blocks.append(para.text)

    for k, table in enumerate(d.tables, start=1):
        rows = [[cell.text for cell in row.cells] for row in table.rows]
        table_md = _md_table(rows)
        if table_md:
            blocks.append(f'## table {k}')
            blocks.append(table_md)

    return '\n\n'.join(blocks)


def _fallback_xlsx(p: Path) -> str:
    import openpyxl

    wb = openpyxl.load_workbook(str(p), read_only=True, data_only=True)
    try:
        blocks: list[str] = []
        for ws in wb.worksheets:
            rows = []
            for r in ws.iter_rows(values_only=True):
                row = list(r)
                # Skip fully empty rows
                if all(cell is None or str(cell).strip() == '' for cell in row):
                    continue
                rows.append([c if c is not None else '' for c in row])
            table_md = _md_table(rows)
            if table_md:
                blocks.append(f'## {ws.title}')
                blocks.append(table_md)
        return '\n\n'.join(blocks)
    finally:
        wb.close()


def _fallback_csv(p: Path) -> str:
    import csv

    with open(p, encoding='utf-8-sig') as f:
        rows = list(csv.reader(f))
    return _md_table(rows)


def _md_table(rows) -> str:
    """Convert *rows* (list of lists) to a markdown table string."""
    if not rows:
        return ''

    header = rows[0]
    num_cols = len(header)

    # Normalize cells: str(), replace '|' with '/', replace newlines
    def _cell(v):
        s = str(v) if v is not None else ''
        s = s.replace('|', '/')
        s = s.replace('\n', ' ')
        return s

    all_rows = [header] + rows[1:]
    # Pad rows to header width
    padded = []
    for row in all_rows:
        r = list(row)
        if len(r) < num_cols:
            r.extend([''] * (num_cols - len(r)))
        elif len(r) > num_cols:
            r = r[:num_cols]
        padded.append([_cell(c) for c in r])

    lines = []
    lines.append('| ' + ' | '.join(padded[0]) + ' |')
    lines.append('| ' + ' | '.join(['---'] * num_cols) + ' |')
    for row in padded[1:]:
        lines.append('| ' + ' | '.join(row) + ' |')

    return '\n'.join(lines)


# ---------------------------------------------------------------------------
# Docling path
# ---------------------------------------------------------------------------

def _docling_markdown(p: Path, build) -> str:
    with _import_lock:
        return _docling_convert(p, build)


def get_converter(build):
    """Build or return a cached DocumentConverter for the given build config."""
    from docling.document_converter import DocumentConverter, PdfFormatOption, ImageFormatOption
    from docling.datamodel.base_models import InputFormat
    from docling.datamodel.pipeline_options import PdfPipelineOptions, TesseractCliOcrOptions

    ocr = build.enabled('kb.docling.ocr')
    langs = list(build.get('kb.docling.ocr.langs', []))
    force_full_page = bool(build.get('kb.docling.ocr.force_full_page', False))
    tables = bool(build.get('kb.docling.tables', False))

    cache_key = (ocr, tuple(langs), force_full_page, tables)

    if cache_key not in _converter_cache:
        opts = PdfPipelineOptions(
            do_ocr=ocr,
            do_table_structure=tables,
        )
        if ocr:
            tess = tessdata_dir()
            os.environ['TESSDATA_PREFIX'] = str(tess)
            opts.ocr_options = TesseractCliOcrOptions(
                lang=langs,
                force_full_page_ocr=force_full_page,
                path=str(tess),
            )

        converter = DocumentConverter(
            format_options={
                InputFormat.PDF: PdfFormatOption(pipeline_options=opts),
                InputFormat.IMAGE: ImageFormatOption(pipeline_options=opts),
            }
        )
        _converter_cache[cache_key] = converter

    return _converter_cache[cache_key]


def _docling_convert(p: Path, build) -> str:
    converter = get_converter(build)
    result = converter.convert(str(p))
    doc = result.document

    suffix = p.suffix.lower()

    if suffix in ('.pdf',) or suffix in IMAGE_SUFFIXES:
        pages = sorted(doc.pages.keys())
        if pages:
            parts = []
            for n in pages:
                parts.append(f'<!-- page {n} -->\n' + doc.export_to_markdown(page_no=n).strip())
            return '\n\n'.join(parts)

    return doc.export_to_markdown()

"""PDF extraction utilities for certificates and invoices.

This module implements extraction of data from PDF files that represent
certificates and invoices.  The extraction logic follows the patterns
defined in :file:`templates.toml`.

The public API consists of :func:`parse_certificate_pdf` and
:func:`parse_invoice_pdf`, which return :class:`kit.models.Certificate`
and :class:`kit.models.Invoice` objects respectively.

"""

from __future__ import annotations

import re
import tomllib
from pathlib import Path
from typing import Dict, Tuple, List

import threading

import pypdfium2 as pdfium

# pdfium is not thread-safe: parallel requests crashed the whole process (native SIGTRAP).
# Share docling's lock when it is installed so its conversions are serialized with ours.
try:
    from docling.utils.locks import pypdfium2_lock as PDFIUM_LOCK
except ImportError:  # docling is an optional extra
    PDFIUM_LOCK = threading.Lock()

from kit.models import Certificate, Invoice, Line
from kit.numbers import parse_decimal, parse_date
from kit.extract import UnknownTemplateError

# ---------------------------------------------------------------------------
# Helper functions
# ---------------------------------------------------------------------------

def _pdf_text(path: str | Path) -> str:
    """Return the concatenated text of all pages in a PDF.

    Parameters
    ----------
    path
        Path to the PDF file.
    """
    return "\n".join(_pdf_pages(path))


def _pdf_pages(path: str | Path) -> List[str]:
    with PDFIUM_LOCK:
        doc = pdfium.PdfDocument(str(path))
        try:
            return [doc.get_page(i).get_textpage().get_text_range() for i in range(len(doc))]
        finally:
            doc.close()



def _all_lines(path: str | Path, pattern: str) -> List[Line]:
    items: List[Line] = []
    for page_no, page_text in enumerate(_pdf_pages(path), start=1):
        items.extend(_parse_lines(page_text, pattern, file_name=Path(path).name, page_no=page_no))
    return items



def _tables(section: str) -> Tuple[Dict[str, str], Dict[str, str]]:
    """Load the TOML templates and return the ``pdf`` section and the
    requested ``section`` (e.g. ``certificate`` or ``invoice``).

    Returns
    -------
    tuple
        ``(pdf_section, section_dict)`` where each element is a mapping
        from key to regex string.
    """
    tmpl_path = Path(__file__).with_name("templates.toml")
    with tmpl_path.open("rb") as f:
        data = tomllib.load(f)
    return data["pdf"], data[section]


def _find(pattern: str, text: str) -> str | None:
    """Return the ``v`` named group from the first match of *pattern*.

    The patterns in :file:`templates.toml` use a named group ``v`` to
    capture the relevant value.
    """
    m = re.search(pattern, text, re.MULTILINE)
    return m.group("v").strip() if m else None


def _parse_lines(text: str, pattern: str, file_name: str = "", page_no: int | None = None) -> List[Line]:
    """Parse table lines matching *pattern* and return a list of
    :class:`kit.models.Line`.
    """
    lines: List[Line] = []
    for raw_line in text.splitlines():
        line = raw_line.strip()
        if not line:
            continue
        m = re.match(pattern, line)
        if not m:
            continue
        # Extract values and convert
        name = m["name"].strip()
        qty = parse_decimal(m["qty"])
        unit = m["unit"].strip()
        amount = parse_decimal(m["amount"])
        source = f"{file_name} · p.{page_no}" if page_no is not None else ""
        lines.append(Line(name=name, qty=qty, unit=unit, amount=amount, source=source))
    return lines

# ---------------------------------------------------------------------------
# Public API
# ---------------------------------------------------------------------------

def parse_certificate_pdf(path: str | Path) -> Certificate:
    """Parse a certificate PDF and return a :class:`Certificate`.

    The function extracts the required fields ``number``, ``order_no`` and
    ``total``.  The ``date`` field is optional.  It also extracts all
    line items using the ``pdf.line`` pattern.
    """
    text = _pdf_text(path)
    pdf_pat, cert_pat = _tables("certificate")

    # Required fields
    required: Dict[str, str] = {}
    for key in ("number", "order_no", "total"):
        val = _find(cert_pat[key], text)
        if val:
            required[key] = val
    missing = [k for k in ("number", "order_no", "total") if k not in required]
    if missing:
        raise UnknownTemplateError("Missing required fields: " + ", ".join(missing))

    # Optional date
    date_str = _find(cert_pat["date"], text)
    date_val = parse_date(date_str) if date_str else None

    # Line items
    line_items = _all_lines(path, pdf_pat["line"])
    if not line_items:
        raise UnknownTemplateError("No line items found")

    total = parse_decimal(required["total"])
    return Certificate(
        number=required["number"],
        order_no=required["order_no"],
        date=date_val,
        lines=line_items,
        total=total,
    )


def parse_invoice_pdf(path: str | Path) -> Invoice:
    """Parse an invoice PDF and return an :class:`Invoice`.

    The function extracts the required fields ``number``, ``order_no``,
    ``net``, ``vat`` and ``total``.  The ``date`` field is optional.
    It also extracts all line items using the ``pdf.line`` pattern.
    """
    text = _pdf_text(path)
    pdf_pat, inv_pat = _tables("invoice")

    # Required fields
    required: Dict[str, str] = {}
    for key in ("number", "order_no", "net", "vat", "total"):
        val = _find(inv_pat[key], text)
        if val:
            required[key] = val
    missing = [k for k in ("number", "order_no", "net", "vat", "total") if k not in required]
    if missing:
        raise UnknownTemplateError("Missing required fields: " + ", ".join(missing))

    # Optional date
    date_str = _find(inv_pat["date"], text)
    date_val = parse_date(date_str) if date_str else None

    # Line items
    line_items = _all_lines(path, pdf_pat["line"])
    if not line_items:
        raise UnknownTemplateError("No line items found")

    return Invoice(
        number=required["number"],
        order_no=required["order_no"],
        date=date_val,
        lines=line_items,
        net=parse_decimal(required["net"]),
        vat=parse_decimal(required["vat"]),
        total=parse_decimal(required["total"]),
    )

__all__ = ["parse_certificate_pdf", "parse_invoice_pdf"]

"""High-level reconciliation service.

Provides file classification, end-to-end reconciliation runs, and CSV export.
"""

from __future__ import annotations

import csv
import io
from pathlib import Path
from typing import List

from kit.extract import parse_order_file
from kit.extract_pdf import _pdf_text, parse_certificate_pdf, parse_invoice_pdf
from kit.reconcile import reconcile


# ---------------------------------------------------------------------------
# File classification
# ---------------------------------------------------------------------------

def classify_file(path: Path) -> str:
    """Classify a file by suffix and (for PDFs) by content keywords.

    Returns one of ``'order'``, ``'certificate'``, ``'invoice'``, or ``'unknown'``.
    """
    suffix = path.suffix.lower()

    if suffix in (".xlsx", ".csv"):
        return "order"

    if suffix == ".pdf":
        try:
            text = _pdf_text(path)
        except Exception:
            return "unknown"
        lower = text.casefold()
        if "aktas" in lower:
            return "certificate"
        if "sąskaita" in lower or "serija ir nr" in lower:
            return "invoice"
        return "unknown"

    return "unknown"


# ---------------------------------------------------------------------------
# Reconciliation run
# ---------------------------------------------------------------------------

def _decimal_to_str(value):
    """Convert a value to str if it is a Decimal, pass None through."""
    if value is None:
        return None
    return str(value)


def run_reconciliation(paths: List[Path]) -> dict:
    """Run reconciliation across a list of file paths.

    Returns a dict with keys ``documents`` (list of document entries) and
    ``results`` (list of reconciliation result dicts).
    """
    documents: List[dict] = []
    orders = []
    certificates = []
    invoices = []

    for path in paths:
        doc_type = classify_file(path)
        doc_entry = {"name": path.name, "type": doc_type, "error": None}

        try:
            if doc_type == "order":
                orders.extend(parse_order_file(path))
            elif doc_type == "certificate":
                certificates.append(parse_certificate_pdf(path))
            elif doc_type == "invoice":
                invoices.append(parse_invoice_pdf(path))
        except ValueError as exc:
            doc_entry["error"] = str(exc)
        except Exception as exc:
            doc_entry["error"] = str(exc)

        documents.append(doc_entry)

    results = reconcile(orders, certificates, invoices)

    return {
        "documents": documents,
        "results": [
            {
                "order_no": r.order_no,
                "status": r.status,
                "discrepancies": [
                    {
                        "kind": d.kind,
                        "line": d.line,
                        "expected": _decimal_to_str(d.expected),
                        "actual": _decimal_to_str(d.actual),
                        "difference": _decimal_to_str(d.difference),
                        "message": d.message,
                        "expected_source": d.expected_source,
                        "actual_source": d.actual_source,
                    }
                    for d in r.discrepancies
                ],
            }
            for r in results
        ],
    }


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------

def to_csv(run: dict) -> str:
    """Export a reconciliation run to CSV text.

    One row per discrepancy; an order with no discrepancies yields one
    row with empty discrepancy fields but its ``order_no`` and ``status``.
    """
    header = [
        "order_no", "status", "kind", "line", "expected", "actual",
        "difference", "expected_source", "actual_source", "message",
    ]

    output = io.StringIO()
    writer = csv.writer(output, lineterminator="\n")
    writer.writerow(header)

    for result in run["results"]:
        discrepancies = result["discrepancies"]
        if discrepancies:
            for d in discrepancies:
                row = [
                    result["order_no"],
                    result["status"],
                    d.get("kind") or "",
                    d.get("line") or "",
                    d.get("expected") or "",
                    d.get("actual") or "",
                    d.get("difference") or "",
                    d.get("expected_source") or "",
                    d.get("actual_source") or "",
                    d.get("message") or "",
                ]
                writer.writerow(row)
        else:
            row = [
                result["order_no"],
                result["status"],
            ] + [""] * 8
            writer.writerow(row)

    return output.getvalue()

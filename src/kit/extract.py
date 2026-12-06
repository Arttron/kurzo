"""Order extraction utilities.

This module implements order extraction from XLSX and CSV files.
It uses the header aliases defined in templates.toml.
"""

from __future__ import annotations

import csv
import datetime as _dt
import os
from pathlib import Path
from typing import Dict, List

import openpyxl
import tomllib

from decimal import Decimal

# Local imports
from kit import numbers
from kit.models import Line, Order

__all__ = [
    "UnknownTemplateError",
    "load_templates",
    "parse_order_file",
]


class UnknownTemplateError(ValueError):
    """Raised when the file format or required headers cannot be detected."""


# ---------------------------------------------------------------------------
# Helpers
# ---------------------------------------------------------------------------

_TEMPLATES_CACHE: Dict[str, Dict[str, List[str]]] | None = None


def load_templates() -> Dict[str, List[str]]:
    """Load the ``templates.toml`` located next to this file.

    Returns a mapping of field names to lists of lower‑case header aliases.
    """
    global _TEMPLATES_CACHE
    if _TEMPLATES_CACHE is not None:
        return _TEMPLATES_CACHE
    path = Path(__file__).with_name("templates.toml")
    with path.open("rb") as f:
        data = tomllib.load(f)
    # ``templates.toml`` contains a section ``[order.columns]``.
    columns = data.get("order", {}).get("columns", {})
    _TEMPLATES_CACHE = columns
    return columns


# Normalise a header cell for matching.
# Strip whitespace, collapse multiple spaces, casefold.


def _normalize_header(cell: str) -> str:
    return " ".join(str(cell).casefold().split())


# Map a normalised header to a field name.
# The mapping is case‑insensitive; alias comparison uses casefold.


def _header_to_field(normalised: str, templates: Dict[str, List[str]]) -> str | None:
    for field, aliases in templates.items():
        if normalised == field:
            return field
        if normalised in (alias.casefold() for alias in aliases):
            return field
    return None


# ---------------------------------------------------------------------------
# Core parsing logic
# ---------------------------------------------------------------------------

REQUIRED_FIELDS = {"order_no", "name", "qty", "amount"}
OPTIONAL_FIELDS = {"date", "customer", "unit"}
ALL_FIELDS = REQUIRED_FIELDS | OPTIONAL_FIELDS


def _convert_value(value, field: str):
    # ``value`` may be str, int, float, Decimal, datetime, or None.
    if field in {"qty", "amount"}:
        if isinstance(value, (int, float, Decimal)):
            return Decimal(str(value))
        if isinstance(value, str):
            return numbers.parse_decimal(value)
        if value is None:
            raise ValueError(f"Missing numeric value for field {field}")
        raise ValueError(f"Unsupported numeric type {type(value)} for field {field}")
    if field == "date":
        if isinstance(value, _dt.datetime):
            return value.date()
        if isinstance(value, _dt.date):
            return value
        if isinstance(value, str):
            return numbers.parse_date(value)
        if value is None or value == "":
            return None
        raise ValueError(f"Unsupported date type {type(value)} for field {field}")
    if field == "customer":
        return str(value).strip() if value is not None else ""
    if field == "unit":
        return str(value).strip() if value is not None else ""
    # ``order_no`` and ``name`` are treated as raw strings.
    if field in {"order_no", "name"}:
        return str(value).strip() if value is not None else ""
    # Should not reach here.
    return str(value)


def parse_order_file(path: str | Path) -> List[Order]:
    """Parse an XLSX or CSV file containing order lines.

    Parameters
    ----------
    path:
        Path to the source file.

    Returns
    -------
    list[Order]
        A list of :class:`Order` objects representing the extracted orders.

    Raises
    ------
    UnknownTemplateError
        If the file type is unsupported or required headers cannot be detected.
    """
    templates = load_templates()
    p = Path(path)
    suffix = p.suffix.lower()
    rows: List[List] = []

    if suffix == ".xlsx":
        wb = openpyxl.load_workbook(p, read_only=True, data_only=True)
        ws = wb[wb.sheetnames[0]]
        sheet_label = f" · {ws.title}"
        rows = [list(row) for row in ws.iter_rows(values_only=True)]
    elif suffix == ".csv":
        with p.open("r", encoding="utf-8-sig") as f:
            sample = f.read(4096)
            f.seek(0)
            try:
                dialect = csv.Sniffer().sniff(sample, delimiters=",;\t")
            except Exception:
                dialect = csv.Sniffer().sniff(sample, delimiters=";")
            reader = csv.reader(f, dialect)
            rows = list(reader)
        sheet_label = ""
    else:
        raise UnknownTemplateError(f"Unsupported file type: {suffix}")

    if not rows:
        return []

    # Find first non‑empty row to use as header.
    header_row: List | None = None
    header_index: int | None = None
    for idx, row in enumerate(rows):
        if any(cell for cell in row if cell is not None and str(cell).strip()):
            header_row = row
            header_index = idx
            break
    if header_row is None:
        return []

    # Build column mapping: column index -> field name.
    column_map: Dict[int, str] = {}
    missing_required = set(REQUIRED_FIELDS)
    for col_idx, cell in enumerate(header_row):
        if cell is None:
            continue
        norm = _normalize_header(str(cell))
        field = _header_to_field(norm, templates)
        if field and field in ALL_FIELDS:
            column_map[col_idx] = field
            if field in missing_required:
                missing_required.remove(field)
    if missing_required:
        raise UnknownTemplateError(
            f"Missing required fields: {', '.join(sorted(missing_required))}"
        )

    # Process data rows.
    orders_dict: Dict[str, Order] = {}
    lines_by_order: Dict[str, List[Line]] = {}

    for row_no, row in enumerate(rows[header_index + 1 :], start=header_index + 2):
        # Skip fully empty rows.
        if not any(cell for cell in row if cell is not None and str(cell).strip()):
            continue
        # Extract values according to column_map.
        extracted: Dict[str, str | Decimal | None] = {}
        for col_idx, field in column_map.items():
            val = row[col_idx] if col_idx < len(row) else None
            try:
                extracted[field] = _convert_value(val, field)
            except Exception as exc:
                # Propagate conversion errors.
                raise exc
        # Order number raw text (before normalization) – use column if present.
        order_no_raw = extracted.get("order_no", "")
        if order_no_raw == "":
            continue  # skip rows without an order number
        order_no_norm = numbers.normalize_order_no(order_no_raw)
        # Build or update Order.
        if order_no_norm not in orders_dict:
            # First occurrence – capture date & customer.
            order_date = extracted.get("date")
            customer = extracted.get("customer", "") or ""
            orders_dict[order_no_norm] = Order(
                number=order_no_raw.strip(),
                date=order_date,
                customer=customer,
                lines=[],
            )
        # Create Line.
        line = Line(
            name=extracted.get("name", "").strip(),
            qty=extracted.get("qty"),
            unit=extracted.get("unit", "").strip() if "unit" in column_map else "",
            amount=extracted.get("amount"),
            source=f"{p.name}{sheet_label} · row {row_no}",
        )
        orders_dict[order_no_norm].lines.append(line)

    # Orders keep first-seen order (dicts preserve insertion order).
    return list(orders_dict.values())



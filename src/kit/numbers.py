"""Utility functions for numbers, dates, and order numbers."""
from __future__ import annotations
import re
from decimal import Decimal
from datetime import date


def parse_decimal(s: str) -> Decimal:
    if s is None:
        raise ValueError("Input cannot be None")
    # Remove all whitespace characters, including NBSP and narrow NBSP
    s_clean = re.sub(r"[\s  ]", "", s)
    if not s_clean:
        raise ValueError("Empty input")
    # Strip leading/trailing currency indicators (EUR or €)
    s_clean = re.sub(r"^(EUR|€)", "", s_clean, flags=re.IGNORECASE)
    s_clean = re.sub(r"(EUR|€)$", "", s_clean, flags=re.IGNORECASE)

    # Detect decimal and thousands separators
    commas = [m.start() for m in re.finditer(",", s_clean)]
    dots = [m.start() for m in re.finditer(r"\.", s_clean)]

    if commas and dots:
        last_comma = commas[-1]
        last_dot = dots[-1]
        if last_comma > last_dot:
            decimal_sep = ","
            thousands_sep = "."
        else:
            decimal_sep = "."
            thousands_sep = ","
    elif commas:
        decimal_sep = ","
        thousands_sep = None
    elif dots:
        decimal_sep = "."
        thousands_sep = None
    else:
        decimal_sep = None
        thousands_sep = None

    if thousands_sep:
        s_clean = s_clean.replace(thousands_sep, "")
    if decimal_sep:
        s_clean = s_clean.replace(decimal_sep, ".")

    if not re.fullmatch(r"-?\d+(\.\d+)?", s_clean):
        raise ValueError(f"Invalid decimal format: {s}")

    return Decimal(s_clean)


def parse_date(s: str) -> date:
    if not isinstance(s, str):
        raise ValueError("Input must be a string")
    # Try ISO format with hyphens
    try:
        return date.fromisoformat(s)
    except ValueError:
        pass

    parts = s.split(".")
    if len(parts) != 3:
        raise ValueError(f"Invalid date format: {s}")

    # Determine order
    if len(parts[0]) == 4:
        year, month, day = parts
    elif len(parts[2]) == 4:
        day, month, year = parts
    else:
        raise ValueError(f"Invalid date format: {s}")

    try:
        return date(int(year), int(month), int(day))
    except Exception as e:
        raise ValueError(f"Invalid date components: {s}") from e


def normalize_order_no(s: str) -> str:
    if not isinstance(s, str):
        raise ValueError("Input must be a string")
    # Remove all whitespace
    s_no_ws = re.sub(r"\s+", "", s)
    # Replace all dash variants with '-'
    dash_pattern = r"[-‐-—−]"
    s_dash = re.sub(dash_pattern, "-", s_no_ws)
    # Collapse repeated dashes
    s_collapse = re.sub(r"-+", "-", s_dash)
    return s_collapse.upper()

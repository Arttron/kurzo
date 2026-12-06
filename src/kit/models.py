from __future__ import annotations

from dataclasses import dataclass, field
from decimal import Decimal
from datetime import date
from typing import List


@dataclass(frozen=True)
class Line:
    name: str
    qty: Decimal
    unit: str
    amount: Decimal  # amount is before VAT
    source: str = ""


@dataclass(frozen=True)
class Order:
    number: str
    date: date | None
    customer: str
    lines: List[Line]


@dataclass(frozen=True)
class Certificate:
    number: str
    order_no: str
    date: date | None
    lines: List[Line]
    total: Decimal


@dataclass(frozen=True)
class Invoice:
    number: str
    order_no: str
    date: date | None
    lines: List[Line]
    net: Decimal
    vat: Decimal
    total: Decimal


@dataclass(frozen=True)
class Discrepancy:
    kind: str
    line: str | None
    expected: Decimal | None
    actual: Decimal | None
    difference: Decimal | None
    message: str
    expected_source: str = ""
    actual_source: str = ""


@dataclass
class OrderResult:
    order_no: str
    status: str
    discrepancies: List[Discrepancy] = field(default_factory=list)

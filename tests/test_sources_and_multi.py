import pytest
from decimal import Decimal
from pathlib import Path

from kit.reconcile import reconcile, normalize_order_no
from kit.extract_pdf import parse_certificate_pdf, parse_invoice_pdf

# Helper builders

def make_line(name: str, qty: Decimal, amount: Decimal, unit: str = "pcs"):
    from kit.models import Line
    return Line(name=name, qty=qty, unit=unit, amount=amount)


def make_order(number: str, lines: list["Line"]):
    from kit.models import Order
    return Order(number=number, date=None, customer="Test Customer", lines=lines)


def make_certificate(number: str, order_no: str, lines: list["Line"], total: Decimal):
    from kit.models import Certificate
    return Certificate(number=number, order_no=order_no, date=None, lines=lines, total=total)


def make_invoice(number: str, order_no: str, lines: list["Line"], net: Decimal, vat: Decimal, total: Decimal):
    from kit.models import Invoice
    return Invoice(number=number, order_no=order_no, date=None, lines=lines, net=net, vat=vat, total=total)


def test_pdf_line_sources():
    demo = Path(__file__).resolve().parent.parent / "demo"
    cert = parse_certificate_pdf(demo / "aktas_118.pdf")
    assert cert.lines[0].source == "aktas_118.pdf · p.1"
    inv = parse_invoice_pdf(demo / "saskaita_118.pdf")
    assert inv.lines[0].source == "saskaita_118.pdf · p.1"


def test_reconcile_returns_one_result_per_order():
    orders = [
        make_order("A-1", [make_line("Item", Decimal("1"), Decimal("10"))]),
        make_order("A-2", [make_line("Item", Decimal("2"), Decimal("20"))]),
        make_order("A-3", [make_line("Item", Decimal("3"), Decimal("30"))]),
    ]
    certs = [
        make_certificate("CERT-1", "A-1", [make_line("Item", Decimal("1"), Decimal("10"))], Decimal("10")),
        make_certificate("CERT-3", "A-3", [make_line("Item", Decimal("3"), Decimal("30"))], Decimal("30")),
    ]
    invs = [
        make_invoice("INV-1", "A-1", [make_line("Item", Decimal("1"), Decimal("10"))], Decimal("10"), Decimal("2.10"), Decimal("12.10")),
        make_invoice("INV-3", "A-3", [make_line("Item", Decimal("3"), Decimal("30"))], Decimal("30"), Decimal("6.30"), Decimal("36.30")),
    ]
    results = reconcile(orders, certs, invs)
    assert len(results) == 3
    assert [r.order_no for r in results] == ["A-1", "A-2", "A-3"]
    assert [r.status for r in results] == ["matched", "missing_certificate", "matched"]


def test_reconcile_no_orders():
    assert reconcile([], [], []) == []


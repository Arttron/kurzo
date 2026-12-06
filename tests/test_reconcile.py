import pytest
from decimal import Decimal
from kit.models import Line, Order, Certificate, Invoice
from kit.reconcile import reconcile, normalize_order_no

# Helper builders

def make_line(name: str, qty: Decimal, amount: Decimal, unit: str = "pcs"):
    return Line(name=name, qty=qty, unit=unit, amount=amount)


def make_order(number: str, lines: list[Line]):
    return Order(number=number, date=None, customer="Test Customer", lines=lines)


def make_certificate(number: str, order_no: str, lines: list[Line], total: Decimal):
    return Certificate(number=number, order_no=order_no, date=None, lines=lines, total=total)


def make_invoice(number: str, order_no: str, lines: list[Line], net: Decimal, vat: Decimal, total: Decimal):
    return Invoice(number=number, order_no=order_no, date=None, lines=lines, net=net, vat=vat, total=total)


# Test (a) fully matched order

def test_full_match():
    order_lines = [make_line("Item A", Decimal("5"), Decimal("50.00"))]
    order = make_order("ORD-001", order_lines)

    cert_lines = [make_line("Item A", Decimal("5"), Decimal("50.00"))]
    cert = make_certificate("CERT-001", "ORD-001", cert_lines, Decimal("50.00"))

    inv_lines = [make_line("Item A", Decimal("5"), Decimal("50.00"))]
    inv = make_invoice("INV-001", "ORD-001", inv_lines, Decimal("50.00"), Decimal("10.50"), Decimal("60.50"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "matched"
    assert res.discrepancies == []

# Test (b) quantity mismatch

def test_quantity_mismatch():
    order_lines = [make_line("Item B", Decimal("8"), Decimal("800.00"))]
    order = make_order("ORD-002", order_lines)

    cert_lines = [make_line("Item B", Decimal("10"), Decimal("800.00"))]
    cert = make_certificate("CERT-002", "ORD-002", cert_lines, Decimal("800.00"))

    inv_lines = [make_line("Item B", Decimal("8"), Decimal("800.00"))]
    inv = make_invoice("INV-002", "ORD-002", inv_lines, Decimal("800.00"), Decimal("168.00"), Decimal("968.00"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "discrepancy"
    assert len(res.discrepancies) == 1
    d = res.discrepancies[0]
    assert d.kind == "quantity_mismatch"
    assert d.difference == Decimal("2")

# Test (c) amount mismatch

def test_amount_mismatch():
    order_lines = [make_line("Item C", Decimal("8"), Decimal("800.00"))]
    order = make_order("ORD-003", order_lines)

    cert_lines = [make_line("Item C", Decimal("8"), Decimal("800.00"))]
    cert = make_certificate("CERT-003", "ORD-003", cert_lines, Decimal("800.00"))

    inv_lines = [make_line("Item C", Decimal("8"), Decimal("1000.00"))]
    inv = make_invoice("INV-003", "ORD-003", inv_lines, Decimal("800.00"), Decimal("168.00"), Decimal("968.00"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "discrepancy"
    assert len(res.discrepancies) == 1
    d = res.discrepancies[0]
    assert d.kind == "amount_mismatch"
    assert d.difference == Decimal("200.00")

# Test (d) vat mismatch

def test_vat_mismatch():
    order_lines = [make_line("Item D", Decimal("10"), Decimal("2500.00"))]
    order = make_order("ORD-004", order_lines)

    cert_lines = [make_line("Item D", Decimal("10"), Decimal("2500.00"))]
    cert = make_certificate("CERT-004", "ORD-004", cert_lines, Decimal("2500.00"))

    inv_lines = [make_line("Item D", Decimal("10"), Decimal("2500.00"))]
    inv = make_invoice("INV-004", "ORD-004", inv_lines, Decimal("2500.00"), Decimal("500.00"), Decimal("3000.00"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "discrepancy"
    assert len(res.discrepancies) == 1
    d = res.discrepancies[0]
    assert d.kind == "vat_mismatch"
    assert d.difference == Decimal("-25.00")

# Test (e) missing certificate

def test_missing_certificate():
    order_lines = [make_line("Item E", Decimal("1"), Decimal("100.00"))]
    order = make_order("ORD-005", order_lines)

    results = reconcile([order], [], [])
    res = results[0]
    assert res.status == "missing_certificate"
    assert any(d.kind == "missing_certificate" for d in res.discrepancies)

# Test (f) missing invoice

def test_missing_invoice():
    order_lines = [make_line("Item F", Decimal("1"), Decimal("100.00"))]
    order = make_order("ORD-006", order_lines)
    cert = make_certificate("CERT-006", "ORD-006", order_lines, Decimal("100.00"))

    results = reconcile([order], [cert], [])
    res = results[0]
    assert res.status == "missing_invoice"
    assert any(d.kind == "missing_invoice" for d in res.discrepancies)

# Test (g) order number with dash variants

def test_order_number_normalization():
    order = make_order("UZS-2026-118", [make_line("Item G", Decimal("1"), Decimal("100.00"))])
    cert = make_certificate("CERT-007", "uzs-2026 – 118", [make_line("Item G", Decimal("1"), Decimal("100.00"))], Decimal("100.00"))
    inv = make_invoice("INV-007", "UZS-2026-118", [make_line("Item G", Decimal("1"), Decimal("100.00"))], Decimal("100.00"), Decimal("21.00"), Decimal("121.00"))
    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "matched"

# Test (h) line name normalization

def test_line_name_normalization():
    order = make_order("ORD-008", [make_line("Item H", Decimal("2"), Decimal("200.00"))])
    cert = make_certificate("CERT-008", "ORD-008", [make_line("  item h  ", Decimal("2"), Decimal("200.00"))], Decimal("200.00"))
    inv = make_invoice("INV-008", "ORD-008", [make_line("Item H", Decimal("2"), Decimal("200.00"))], Decimal("200.00"), Decimal("42.00"), Decimal("242.00"))
    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "matched"

# Test (i) certificate line not in order

def test_line_not_in_order():
    order = make_order("ORD-009", [make_line("Item I", Decimal("1"), Decimal("100.00"))])
    cert = make_certificate("CERT-009", "ORD-009", [make_line("Item I", Decimal("1"), Decimal("100.00")), make_line("Extra Item", Decimal("3"), Decimal("300.00"))], Decimal("400.00"))
    inv = make_invoice("INV-009", "ORD-009", [make_line("Item I", Decimal("1"), Decimal("100.00")), make_line("Extra Item", Decimal("3"), Decimal("300.00"))], Decimal("400.00"), Decimal("84.00"), Decimal("484.00"))
    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert any(d.kind == "line_not_in_order" for d in res.discrepancies)
    d = next(d for d in res.discrepancies if d.kind == "line_not_in_order")
    assert d.actual == Decimal("3")

# Test (j) multiple certificates, first used

def test_multiple_certificates():
    order = make_order("ORD-010", [make_line("Item J", Decimal("1"), Decimal("100.00"))])
    cert1 = make_certificate("CERT-010-A", "ORD-010", [make_line("Item J", Decimal("1"), Decimal("100.00"))], Decimal("100.00"))
    cert2 = make_certificate("CERT-010-B", "ORD-010", [make_line("Item J", Decimal("2"), Decimal("200.00"))], Decimal("200.00"))
    inv = make_invoice("INV-010", "ORD-010", [make_line("Item J", Decimal("1"), Decimal("100.00"))], Decimal("100.00"), Decimal("21.00"), Decimal("121.00"))
    results = reconcile([order], [cert1, cert2], [inv])
    res = results[0]
    # cert1 should be used, no discrepancy
    assert res.status == "matched"


def test_quantity_mismatch_sources():
    order_lines = [Line("Item B", Decimal("8"), "pcs", Decimal("800.00"), source="o.xlsx · S · row 2")]
    order = make_order("ORD-002", order_lines)

    cert_lines = [Line("Item B", Decimal("10"), "pcs", Decimal("800.00"), source="a.pdf · p.1")]
    cert = make_certificate("CERT-002", "ORD-002", cert_lines, Decimal("800.00"))

    inv_lines = [Line("Item B", Decimal("8"), "pcs", Decimal("800.00"), source="saskaita_118.pdf · p.1")]
    inv = make_invoice("INV-002", "ORD-002", inv_lines, Decimal("800.00"), Decimal("168.00"), Decimal("968.00"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "discrepancy"
    assert len(res.discrepancies) == 1
    d = res.discrepancies[0]
    assert d.kind == "quantity_mismatch"
    assert d.difference == Decimal("2")
    assert d.expected_source == "o.xlsx · S · row 2"
    assert d.actual_source == "a.pdf · p.1"


def test_amount_mismatch_sources():
    order_lines = [Line("Item C", Decimal("8"), "pcs", Decimal("800.00"), source="a.pdf · p.1")]
    order = make_order("ORD-003", order_lines)

    cert_lines = [Line("Item C", Decimal("8"), "pcs", Decimal("800.00"), source="a.pdf · p.1")]
    cert = make_certificate("CERT-003", "ORD-003", cert_lines, Decimal("800.00"))

    inv_lines = [Line("Item C", Decimal("8"), "pcs", Decimal("1000.00"), source="saskaita_118.pdf · p.1")]
    inv = make_invoice("INV-003", "ORD-003", inv_lines, Decimal("800.00"), Decimal("168.00"), Decimal("968.00"))

    results = reconcile([order], [cert], [inv])
    res = results[0]
    assert res.status == "discrepancy"
    assert len(res.discrepancies) == 1
    d = res.discrepancies[0]
    assert d.kind == "amount_mismatch"
    assert d.difference == Decimal("200.00")
    assert d.expected_source == "a.pdf · p.1"
    assert d.actual_source == "saskaita_118.pdf · p.1"

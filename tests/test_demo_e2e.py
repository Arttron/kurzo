"""
Test end-to-end reconciliation of demo data.
"""

from pathlib import Path
from decimal import Decimal

from kit.extract import parse_order_file
from kit.extract_pdf import parse_certificate_pdf, parse_invoice_pdf
from kit.reconcile import reconcile

# Helper function to run demo data

def run_demo():
    demo_dir = Path(__file__).resolve().parent.parent / "demo"
    orders = parse_order_file(demo_dir / "uzsakymai.xlsx")
    cert = parse_certificate_pdf(demo_dir / "aktas_118.pdf")
    inv = parse_invoice_pdf(demo_dir / "saskaita_118.pdf")
    return reconcile(orders, [cert], [inv])

# Tests

def test_demo_has_exactly_one_discrepancy():
    results = run_demo()
    assert len(results) == 1
    result = results[0]
    assert result.order_no == "UZS-2026-118"
    assert result.status == "discrepancy"
    assert len(result.discrepancies) == 1

def test_demo_discrepancy_is_the_200_euro_amount():
    results = run_demo()
    discrepancy = results[0].discrepancies[0]
    assert discrepancy.kind == "amount_mismatch"
    assert discrepancy.line == "Montavimo darbai"
    assert discrepancy.expected == Decimal("800")
    assert discrepancy.actual == Decimal("1000")
    assert discrepancy.difference == Decimal("200")

def test_demo_without_invoice():
    orders = parse_order_file(Path(__file__).resolve().parent.parent / "demo" / "uzsakymai.xlsx")
    # only certificate, no invoice
    results = reconcile(orders, [parse_certificate_pdf(Path(__file__).resolve().parent.parent / "demo" / "aktas_118.pdf")], [])
    assert len(results) == 1
    assert results[0].status == "missing_invoice"

def test_demo_without_certificate():
    orders = parse_order_file(Path(__file__).resolve().parent.parent / "demo" / "uzsakymai.xlsx")
    results = reconcile(orders, [], [parse_invoice_pdf(Path(__file__).resolve().parent.parent / "demo" / "saskaita_118.pdf")])
    assert len(results) == 1
    assert results[0].status == "missing_certificate"


def test_demo_discrepancy_sources():
    results = run_demo()
    discrepancy = results[0].discrepancies[0]
    assert discrepancy.expected_source == "aktas_118.pdf · p.1"
    assert discrepancy.actual_source == "saskaita_118.pdf · p.1"

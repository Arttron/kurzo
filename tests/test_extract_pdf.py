import pathlib
import pytest
import decimal
from datetime import date
from kit.extract import UnknownTemplateError
from kit.extract_pdf import parse_certificate_pdf, parse_invoice_pdf

# Paths to demo PDFs
BASE = pathlib.Path(__file__).resolve().parent.parent / "demo"


def test_certificate_pdf():
    cert = parse_certificate_pdf(BASE / "aktas_118.pdf")
    assert cert.number == "AKT-118"
    assert cert.order_no == "UZS-2026-118"
    assert cert.date == date(2026, 12, 1)
    assert len(cert.lines) == 3
    first = cert.lines[0]
    assert first.name == "Montavimo darbai"
    assert first.qty == decimal.Decimal("8")
    assert first.unit == "val."
    assert first.amount == decimal.Decimal("800.00")
    assert cert.total == decimal.Decimal("2420.00")


def test_invoice_pdf():
    inv = parse_invoice_pdf(BASE / "saskaita_118.pdf")
    assert inv.number == "SF 2026-0457"
    assert inv.order_no == "UZS-2026-118"
    assert inv.date == date(2026, 12, 3)
    assert inv.net == decimal.Decimal("2620.00")
    assert inv.vat == decimal.Decimal("550.20")
    assert inv.total == decimal.Decimal("3170.20")
    assert len(inv.lines) > 0
    first = inv.lines[0]
    assert first.qty == decimal.Decimal("10")
    assert first.amount == decimal.Decimal("1000.00")


def test_unknown_pdf(tmp_path):
    # Create a simple PDF with ReportLab
    from reportlab.pdfgen import canvas
    path = tmp_path / "hello.pdf"
    c = canvas.Canvas(str(path))
    c.drawString(100, 750, "Hello world")
    c.showPage()
    c.save()
    with pytest.raises(UnknownTemplateError):
        parse_certificate_pdf(path)

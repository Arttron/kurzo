import sys, os
sys.path.insert(0, os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
import pytest
from datetime import date
from decimal import Decimal
from src.kit.numbers import parse_decimal, parse_date, normalize_order_no


def test_parse_decimal_examples():
    assert parse_decimal('1 234,56') == Decimal('1234.56')
    assert parse_decimal('1.234,56') == Decimal('1234.56')
    assert parse_decimal('1,234.56') == Decimal('1234.56')
    assert parse_decimal('200') == Decimal('200')
    assert parse_decimal('45,00 €') == Decimal('45.00')
    assert parse_decimal('-12,5') == Decimal('-12.5')


def test_parse_decimal_errors():
    with pytest.raises(ValueError):
        parse_decimal('')
    with pytest.raises(ValueError):
        parse_decimal('abc')


def test_parse_date_examples():
    assert parse_date('2023-04-15') == date(2023, 4, 15)
    assert parse_date('2023.04.15') == date(2023, 4, 15)
    assert parse_date('15.04.2023') == date(2023, 4, 15)


def test_parse_date_errors():
    with pytest.raises(ValueError):
        parse_date('13/45/2026')


def test_normalize_order_no_examples():
    assert normalize_order_no(' uzs 2026 – 118 ') == 'UZS2026-118'
    assert normalize_order_no(' uzs-2026 – 118 ') == 'UZS-2026-118'
    assert normalize_order_no('uzs-2026-118') == 'UZS-2026-118'
    assert normalize_order_no('UZS 2026-118') == 'UZS2026-118'

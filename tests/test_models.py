import dataclasses
import pytest
import os
import sys
from decimal import Decimal

sys.path.append(os.path.abspath(os.path.join(os.path.dirname(__file__), '..')))
from src.kit.models import Line, Order


def test_line_and_order():
    line = Line(name="Test Item", qty=Decimal("2.5"), unit="pcs", amount=Decimal("10.00"))
    order = Order(number="ORD001", date=None, customer="Customer A", lines=[line])
    assert line.name == "Test Item"
    assert line.qty == Decimal("2.5")
    assert line.unit == "pcs"
    assert line.amount == Decimal("10.00")
    assert order.number == "ORD001"
    assert order.date is None
    assert order.customer == "Customer A"
    assert order.lines == [line]


def test_frozen_line_assignment():
    line = Line(name="Item", qty=Decimal("1"), unit="unit", amount=Decimal("5.00"))
    with pytest.raises(dataclasses.FrozenInstanceError):
        line.name = "x"

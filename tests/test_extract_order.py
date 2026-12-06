import csv
from pathlib import Path
from decimal import Decimal
from kit import extract
from openpyxl import Workbook


def test_demo_xlsx(tmp_path):
    # Load demo file
    demo_path = Path(__file__).resolve().parent.parent / "demo" / "uzsakymai.xlsx"
    orders = extract.parse_order_file(demo_path)
    assert len(orders) == 1
    order = orders[0]
    assert order.number == "UZS-2026-118"
    assert len(order.lines) == 3
    assert order.lines[0].name == "Montavimo darbai"
    assert order.lines[0].qty == Decimal("8")
    total = sum(l.amount for l in order.lines)
    assert total == Decimal("2420")


def test_demo_csv(tmp_path):
    csv_path = tmp_path / "orders.csv"
    # Russian headers
    headers = ["Заказ №", "Позиция", "Количество", "Сумма без НДС"]
    rows = [
        ["A-1", "Работа", "2", "1 234,50"],
        ["A-1", "Материал", "1", "10,00"],
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)
    orders = extract.parse_order_file(csv_path)
    assert len(orders) == 1
    order = orders[0]
    assert order.number == "A-1"
    amounts = [l.amount for l in order.lines]
    assert amounts == [Decimal("1234.50"), Decimal("10.00")]


def test_missing_amount(tmp_path):
    # Create xlsx without amount column
    wb = Workbook()
    ws = wb.active
    ws.append(["order no", "pozicija", "kiekis", "mato vnt."])
    ws.append(["123", "item", 5, "vnt."])
    xlsx_path = tmp_path / "no_amount.xlsx"
    wb.save(xlsx_path)
    try:
        extract.parse_order_file(xlsx_path)
    except extract.UnknownTemplateError as e:
        assert "amount" in str(e)
    else:
        raise AssertionError("Expected UnknownTemplateError")


def test_multiple_orders(tmp_path):
    # CSV with two orders
    csv_path = tmp_path / "multi.csv"
    headers = ["Заказ №", "Позиция", "Количество", "Сумма без НДС"]
    rows = [
        ["A-1", "Item1", "1", "100"],
        ["B-2", "Item2", "2", "200"],
    ]
    with csv_path.open("w", newline="", encoding="utf-8") as f:
        writer = csv.writer(f, delimiter=";")
        writer.writerow(headers)
        writer.writerows(rows)
    orders = extract.parse_order_file(csv_path)
    assert len(orders) == 2
    nums = sorted(o.number for o in orders)
    assert nums == ["A-1", "B-2"]


def test_demo_xlsx_source():
    demo_path = Path(__file__).resolve().parent.parent / "demo" / "uzsakymai.xlsx"
    orders = extract.parse_order_file(demo_path)
    order = orders[0]
    assert order.lines[0].source == "uzsakymai.xlsx · Užsakymai · row 2"

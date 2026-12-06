#!/usr/bin/env python3
# -*- coding: utf-8 -*-

import os
from pathlib import Path

from openpyxl import Workbook
from reportlab.pdfgen import canvas
from reportlab.lib.pagesizes import A4
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont

# Data constants
ORDER_NUMBER = 'UZS-2026-118'
ORDER_DATE = '2026-11-28'
CUSTOMER = 'UAB Baltijos statyba'

LINES = [
    ('Montavimo darbai', 8, 'val.', 100.00, 800.00),
    ('Medžiagos', 1, 'kompl.', 1500.00, 1500.00),
    ('Transportas', 1, 'reis.', 120.00, 120.00),
]

# PDF text lines
AKT_LINES = [
    'ATLIKTŲ DARBŲ AKTAS Nr. AKT-118',
    'Užsakymo Nr.: UZS-2026-118',
    'Data: 2026-12-01',
    'Pavadinimas  Kiekis  Mato vnt.  Suma be PVM',
    'Montavimo darbai  8  val.  800,00',
    'Medžiagos  1  kompl.  1 500,00',
    'Transportas  1  reis.  120,00',
    'Viso be PVM: 2 420,00',
]

SASKAITA_LINES = [
    'PVM SĄSKAITA FAKTŪRA',
    'Serija ir Nr.: SF 2026-0457',
    'Užsakymo Nr.: UZS-2026-118',
    'Data: 2026-12-03',
    'Pavadinimas  Kiekis  Mato vnt.  Suma be PVM',
    'Montavimo darbai  10  val.  1 000,00',
    'Medžiagos  1  kompl.  1 500,00',
    'Transportas  1  reis.  120,00',
    'Suma be PVM: 2 620,00',
    'PVM 21%: 550,20',
    'Suma su PVM: 3 170,20',
]


def get_demo_dir() -> Path:
    return Path(__file__).resolve().parent.parent / 'demo'


def ensure_demo_dir(demo_dir: Path):
    demo_dir.mkdir(parents=True, exist_ok=True)


def write_excel(demo_dir: Path):
    wb = Workbook()
    ws = wb.active
    ws.title = 'Užsakymai'
    headers = ['Užsakymo Nr.', 'Data', 'Klientas', 'Pozicija', 'Kiekis', 'Mato vnt.', 'Kaina', 'Suma be PVM']
    ws.append(headers)
    for name, qty, unit, unit_price, amount in LINES:
        ws.append([ORDER_NUMBER, ORDER_DATE, CUSTOMER, name, qty, unit, unit_price, amount])
    file_path = demo_dir / 'uzsakymai.xlsx'
    wb.save(str(file_path))


def write_pdf(demo_dir: Path, file_name: str, lines: list[str]):
    file_path = demo_dir / file_name
    c = canvas.Canvas(str(file_path), pagesize=A4)
    pdfmetrics.registerFont(TTFont('DemoFont', '/Library/Fonts/Arial Unicode.ttf'))
    c.setFont('DemoFont', 11)
    y = 780
    for line in lines:
        c.drawString(50, y, line)
        y -= 20
    c.save()


def write_pdf_akt(demo_dir: Path):
    write_pdf(demo_dir, 'aktas_118.pdf', AKT_LINES)


def write_pdf_sask(demo_dir: Path):
    write_pdf(demo_dir, 'saskaita_118.pdf', SASKAITA_LINES)


def main():
    demo_dir = get_demo_dir()
    ensure_demo_dir(demo_dir)
    write_excel(demo_dir)
    write_pdf_akt(demo_dir)
    write_pdf_sask(demo_dir)


if __name__ == '__main__':
    main()

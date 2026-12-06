"""Tests for kit.service module."""

from __future__ import annotations

import io
from pathlib import Path

import openpyxl
import pytest

from kit.service import classify_file, run_reconciliation, to_csv


DEMO = Path(__file__).resolve().parent.parent / "demo"


# ---------------------------------------------------------------------------
# Demo reconciliation
# ---------------------------------------------------------------------------

class TestDemoReconciliation:
    """Run reconciliation on the three demo files and assert expected results."""

    @pytest.fixture(scope="class")
    def demo_run(self):
        """Run reconciliation on all demo files."""
        files = sorted(DEMO.iterdir())
        return run_reconciliation(files)

    def test_document_types(self, demo_run):
        """Documents are classified correctly."""
        doc_map = {d["name"]: d["type"] for d in demo_run["documents"]}
        assert doc_map["uzsakymai.xlsx"] == "order"
        assert doc_map["aktas_118.pdf"] == "certificate"
        assert doc_map["saskaita_118.pdf"] == "invoice"

    def test_one_result_with_discrepancy(self, demo_run):
        """One result, status 'discrepancy', one amount_mismatch discrepancy."""
        results = demo_run["results"]
        assert len(results) == 1
        result = results[0]
        assert result["status"] == "discrepancy"
        assert len(result["discrepancies"]) == 1
        disc = result["discrepancies"][0]
        assert disc["kind"] == "amount_mismatch"
        assert disc["line"] == "Montavimo darbai"
        # str(Decimal("200.00")) == "200.00" — assert the actual string value
        assert disc["difference"] == "200.00"


# ---------------------------------------------------------------------------
# Unknown file type
# ---------------------------------------------------------------------------

class TestUnknownFileType:
    """A .txt file gets type 'unknown' and does not break the run."""

    def test_unknown_file(self, tmp_path):
        notes = tmp_path / "notes.txt"
        notes.write_text("just some notes")
        run = run_reconciliation([notes])
        assert len(run["documents"]) == 1
        assert run["documents"][0]["type"] == "unknown"
        assert run["documents"][0]["error"] is None
        assert run["results"] == []


# ---------------------------------------------------------------------------
# CSV export
# ---------------------------------------------------------------------------

class TestToCSV:
    """to_csv produces the expected header and rows."""

    @pytest.fixture(scope="class")
    def demo_run(self):
        files = sorted(DEMO.iterdir())
        return run_reconciliation(files)

    def test_header(self, demo_run):
        csv_text = to_csv(demo_run)
        lines = csv_text.splitlines()
        assert lines[0] == "order_no,status,kind,line,expected,actual,difference,expected_source,actual_source,message"

    def test_two_lines(self, demo_run):
        """Header + 1 discrepancy row = 2 lines total."""
        csv_text = to_csv(demo_run)
        lines = csv_text.splitlines()
        assert len(lines) == 2

    def test_row_content(self, demo_run):
        csv_text = to_csv(demo_run)
        lines = csv_text.splitlines()
        row = lines[1]
        assert "amount_mismatch" in row
        assert "aktas_118.pdf · p.1" in row


# ---------------------------------------------------------------------------
# Broken XLSX
# ---------------------------------------------------------------------------

class TestBrokenXLSX:
    """A broken xlsx produces a document error."""

    def test_broken_xlsx(self, tmp_path):
        broken = tmp_path / "broken.xlsx"
        wb = openpyxl.Workbook()
        ws = wb.active
        ws.append(["Foo"])
        wb.save(str(broken))

        run = run_reconciliation([broken])
        assert len(run["documents"]) == 1
        assert run["documents"][0]["error"] is not None

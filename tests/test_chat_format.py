# tests/test_chat_format.py
"""Tests for Lithuanian number formatting and Russian-language hint in kit.chat."""

from kit.chat import Excerpt, _lt_number, build_messages, discrepancy_excerpts


class TestLtNumber:
    def test_thousand(self):
        assert _lt_number("1000.00") == "1 000,00"

    def test_under_thousand(self):
        assert _lt_number("800.00") == "800,00"

    def test_integer_thousand(self):
        assert _lt_number("2620") == "2 620"

    def test_negative(self):
        assert _lt_number("-25.00") == "-25,00"

    def test_none(self):
        assert _lt_number(None) == "—"

    def test_non_numeric(self):
        assert _lt_number("abc") == "abc"


class TestRussianHint:
    def test_cyrillic_question_gets_hint(self):
        messages = build_messages(
            "Почему сумма счёта больше?",
            [Excerpt(1, "a.pdf · p.1", "tekstas")],
        )
        assert messages[1]["content"].endswith(
            "Atsakyk rusų kalba (отвечай на русском языке)."
        )

    def test_lithuanian_question_no_hint(self):
        messages = build_messages(
            "Kodėl?",
            [Excerpt(1, "a.pdf · p.1", "tekstas")],
        )
        assert "rusų" not in messages[1]["content"]


class TestDiscrepancyLtFormat:
    def test_lt_numbers_in_excerpts(self):
        run = {
            "results": [
                {
                    "order_no": "UZS-2026-118",
                    "status": "discrepancy",
                    "discrepancies": [
                        {
                            "kind": "amount_mismatch",
                            "line": "Montavimo darbai",
                            "expected": "800.00",
                            "actual": "1000.00",
                            "difference": "200.00",
                            "expected_source": "aktas_118.pdf · p.1",
                            "actual_source": "saskaita_118.pdf · p.1",
                            "message": "",
                        }
                    ],
                }
            ]
        }
        excerpts = discrepancy_excerpts(run)
        assert len(excerpts) == 3
        assert excerpts[1].text == "Montavimo darbai: 1 000,00"
        assert "skirtumas 200,00" in excerpts[2].text

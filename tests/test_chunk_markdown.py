"""Tests for chunk_markdown in chunking.py."""

from kit.chunking import chunk_markdown, chunk_text, chunk_table


class TestPlain:
    def test_plain_no_markers(self):
        md = "First line\nSecond line"
        result = chunk_markdown(md, "doc.md")
        baseline = chunk_text(md, "doc.md")
        assert len(result) == len(baseline)
        for c, b in zip(result, baseline):
            assert c.text == b.text
            assert c.source == b.source
            assert c.source == "doc.md"  # page is None

    def test_empty(self):
        assert chunk_markdown("", "doc.md") == []

    def test_whitespace_only(self):
        assert chunk_markdown("   \n  \n  ", "doc.md") == []


class TestPages:
    def test_two_pages(self):
        md = (
            "<!-- page 1 -->\n"
            "Alpha text\n"
            "<!-- page 2 -->\n"
            "Beta text"
        )
        result = chunk_markdown(md, "doc.md")
        # Compare with chunk_text sources per page
        alpha_baseline = chunk_text("Alpha text", "doc.md", page=1)
        beta_baseline = chunk_text("Beta text", "doc.md", page=2)
        assert len(result) == 2
        assert "p.1" in result[0].source
        assert result[0].text == "Alpha text"
        assert "p.2" in result[1].source
        assert result[1].text == "Beta text"

    def test_text_before_first_marker_has_page_none(self):
        md = "Before marker\n<!-- page 1 -->\nAfter marker"
        result = chunk_markdown(md, "doc.md")
        assert len(result) == 2
        assert result[0].source == "doc.md"  # no page
        assert result[0].text == "Before marker"
        assert "p.1" in result[1].source
        assert result[1].text == "After marker"


class TestTables:
    def test_table_under_heading(self):
        md = (
            "## Kainos\n"
            "| Prekė | Kaina |\n"
            "|---|---|\n"
            "| Obuolys | 2.50 |\n"
            "| Bananas | 1.80 |\n"
        )
        result = chunk_markdown(md, "doc.md")
        # 1 text chunk (heading) + 2 table chunks (one per data row)
        assert len(result) == 3
        text_chunk = result[0]
        table_chunks = result[1:]
        assert "Kainos" in text_chunk.text
        for c in table_chunks:
            assert "Kainos" in c.source
            assert "Prekė: " in c.text
            assert "Kaina: " in c.text

    def test_table_on_page_no_heading(self):
        md = (
            "<!-- page 3 -->\n"
            "| A | B |\n"
            "|---|---|\n"
            "| x | y |\n"
        )
        result = chunk_markdown(md, "doc.md")
        assert len(result) == 1
        assert "p.3" in result[0].source
        assert "table 1" in result[0].source

    def test_small_table_treated_as_text(self):
        """Table with only header (no data rows) is plain text."""
        md = (
            "| A | B |\n"
            "|---|---|\n"
        )
        result = chunk_markdown(md, "doc.md")
        # Treated as plain text through chunk_text
        assert len(result) == 1
        assert "| A | B |" in result[0].text

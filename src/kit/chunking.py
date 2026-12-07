"""Document chunking utilities."""

import re
from dataclasses import dataclass


@dataclass(frozen=True)
class Chunk:
    text: str
    source: str
    heading: str
    doc: str


HEADING_RE = re.compile(
    r'^\s*(?:(?:skyrius|straipsnis|punktas)\b|#{1,6}\s|\d+(?:\.\d+)*[.)]\s)',
    re.IGNORECASE,
)


def chunk_text(text: str, doc: str, page: int | None = None, max_chars: int = 1200) -> list[Chunk]:
    """Split *text* into chunks bounded by *max_chars*."""
    if not text or not text.strip():
        return []

    lines = text.splitlines()

    # Group lines into sections by heading
    sections: list[tuple[str, list[str]]] = []
    current_heading = ""
    current_body: list[str] = []

    for line in lines:
        if HEADING_RE.match(line):
            if current_body or current_heading == "":
                sections.append((current_heading, current_body))
            current_heading = line.strip().lstrip("#").strip()
            current_body = [line]
        else:
            current_body.append(line)

    sections.append((current_heading, current_body))

    results: list[Chunk] = []

    for heading, body in sections:
        joined = "\n".join(body).strip()
        if not joined:
            continue

        if len(joined) <= max_chars:
            results.append(Chunk(
                text=joined,
                source=f"{doc} · p.{page}" if page is not None else doc,
                heading=heading,
                doc=doc,
            ))
            continue

        # Split long section into paragraphs (separated by blank lines)
        paragraphs = re.split(r'\n\s*\n', joined)
        paragraphs = [p.strip() for p in paragraphs if p.strip()]

        # Greedy pack paragraphs into chunks
        chunks_for_section: list[str] = []
        current = ""
        for para in paragraphs:
            if not current:
                current = para
            elif len(current) + 1 + len(para) <= max_chars:
                current += "\n" + para
            else:
                chunks_for_section.append(current)
                current = para
        if current:
            chunks_for_section.append(current)

        # Hard-split any chunk still exceeding max_chars
        final_chunks: list[str] = []
        for chunk in chunks_for_section:
            if len(chunk) <= max_chars:
                final_chunks.append(chunk)
                continue
            # Hard split at last whitespace before max_chars
            while len(chunk) > max_chars:
                split_at = chunk.rfind(" ", 0, max_chars)
                if split_at == -1:
                    split_at = max_chars
                final_chunks.append(chunk[:split_at])
                chunk = chunk[split_at:].lstrip()
            if chunk:
                final_chunks.append(chunk)

        for piece in final_chunks:
            results.append(Chunk(
                text=piece,
                source=f"{doc} · p.{page}" if page is not None else doc,
                heading=heading,
                doc=doc,
            ))

    return results


def chunk_table(rows: list[list], doc: str, sheet: str | None = None) -> list[Chunk]:
    """Convert tabular *rows* into Chunk objects."""
    if not rows:
        return []

    headers = [str(cell).strip() if cell is not None else "" for cell in rows[0]]
    chunks: list[Chunk] = []

    for i, row in enumerate(rows[1:], start=2):
        values = [str(cell).strip() if cell is not None else "" for cell in row]
        if not any(values):
            continue

        parts = []
        for h, v in zip(headers, values):
            if v != "" and h != "":
                parts.append(f"{h}: {v}")

        text = "; ".join(parts)
        if not text:
            continue

        source = f"{doc} · {sheet} · row {i}" if sheet else f"{doc} · row {i}"

        chunks.append(Chunk(
            text=text,
            source=source,
            heading="",
            doc=doc,
        ))

    return chunks


PAGE_MARK_RE = re.compile(r'^<!--\s*page\s+(\d+)\s*-->\s*$')


def _parse_markdown_table_block(lines: list[str]) -> list[list[str]] | None:
    """Parse a block of markdown table lines into rows (header + data).

    Returns None if the table has fewer than 2 data rows after dropping separators.
    """
    parsed_rows: list[list[str]] = []
    separator_re = re.compile(r'^:?-{3,}:?$')

    for line in lines:
        stripped = line.strip()
        if not stripped.startswith('|'):
            continue
        # Strip leading/trailing '|', split on '|', strip each cell
        cells = [c.strip() for c in stripped.strip('|').split('|')]
        # Check if this is a separator row
        if all(separator_re.match(c) for c in cells):
            continue
        parsed_rows.append(cells)

    if len(parsed_rows) < 2:
        return None
    return parsed_rows


def chunk_markdown(md: str, doc: str, max_chars: int = 1200) -> list[Chunk]:
    """Split markdown into pages, then into text and table chunks."""
    all_lines = md.splitlines()

    # Split into pages: list of (page_num_or_None, lines_for_that_page)
    pages: list[tuple[int | None, list[str]]] = []
    current_page: int | None = None
    current_lines: list[str] = []

    for line in all_lines:
        m = PAGE_MARK_RE.match(line)
        if m:
            pages.append((current_page, current_lines))
            current_page = int(m.group(1))
            current_lines = []
        else:
            current_lines.append(line)
    pages.append((current_page, current_lines))

    heading_re = re.compile(r'^(#{1,6})\s+(.*?)\s*$')
    table_count = 0
    results: list[Chunk] = []

    for page_num, page_lines in pages:
        text_chunks: list[Chunk] = []
        table_chunks: list[Chunk] = []

        # Separate table blocks from plain text
        plain_lines: list[str] = []
        table_block_lines: list[str] | None = None
        last_heading: str = ""

        for line in page_lines:
            # Check for heading
            hm = heading_re.match(line)
            if hm:
                last_heading = hm.group(2).strip()

            # Check if line starts a table (stripped starts with '|')
            if line.strip().startswith('|'):
                if table_block_lines is None:
                    table_block_lines = []
                table_block_lines.append(line)
            else:
                if table_block_lines is not None:
                    # End of table block — process it
                    rows = _parse_markdown_table_block(table_block_lines)
                    if rows is not None:
                        table_count += 1
                        if last_heading:
                            label = last_heading
                        else:
                            label = f'table {table_count}'
                        if page_num is not None:
                            label = f'p.{page_num} · {label}'
                        table_chunks.extend(chunk_table(rows, doc, sheet=label))
                    else:
                        # Too few rows — treat as plain text
                        plain_lines.extend(table_block_lines)
                    table_block_lines = None
                plain_lines.append(line)

        # Handle trailing table block
        if table_block_lines is not None:
            rows = _parse_markdown_table_block(table_block_lines)
            if rows is not None:
                table_count += 1
                if last_heading:
                    label = last_heading
                else:
                    label = f'table {table_count}'
                if page_num is not None:
                    label = f'p.{page_num} · {label}'
                table_chunks.extend(chunk_table(rows, doc, sheet=label))
            else:
                plain_lines.extend(table_block_lines)

        # Process plain text through chunk_text
        text = '\n'.join(plain_lines)
        text_chunks = chunk_text(text, doc, page=page_num, max_chars=max_chars)

        results.extend(text_chunks)
        results.extend(table_chunks)

    return results

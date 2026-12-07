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

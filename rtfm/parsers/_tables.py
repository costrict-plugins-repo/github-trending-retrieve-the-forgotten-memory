"""Ruled tables of a PDF page, read as tables.

A MIDI implementation chart is a grid: parameter, CC number, NRPN number,
range, one column each. Read block by block, its cells came out one after the
other with nothing to say which number belonged to which parameter. A table
drawn with rules is found from its rules (pdfplumber), and each row is written
on its own line, cells separated by `` | ``:

    Parameter | CC MSB | CC LSB | NRPN MSB | NRPN LSB
    Attack Time | 78 |  | 1 | 24

A cell merged over several rows repeats its value on each, so that every row
reads on its own — "OSC 1 | Wave | CC#77" and "OSC 1 | Control1 | CC#14". A row
holding a single title over the whole width is written as the title alone.

Tables without rules are left to the text: telling a table from columns of
prose without rules takes a layout model, not this module.
"""
from __future__ import annotations

import re
import time
from pathlib import Path

Box = tuple[float, float, float, float]

#: Time spent looking for tables in one document before giving up on the rest
#: of it. A score or a technical drawing is a forest of rules; its text is
#: still read, only not as tables.
TABLE_BUDGET_S = 120.0


def _cell(text: str | None) -> str | None:
    return None if text is None else " ".join(text.split())


def worth_keeping(rows: list[list[str | None]]) -> bool:
    """Whether a grid of cells is a table: two rows and two columns at
    least, and text in at least half of its cells — not a frame around a
    note, nor the staves of a score."""
    if len(rows) < 2 or max((len(r) for r in rows), default=0) < 2:
        return False
    cells = [c for r in rows for c in r if c is not None]
    filled = [c for c in cells if c.strip()]
    return bool(cells) and len(filled) * 2 >= len(cells)


def table_text(rows: list[list[str | None]]) -> str:
    """The rows of a table, one per line, cells separated by `` | ``.

    ``None`` is a cell merged with another: the one above it, whose value it
    repeats, or — on a row whose only cell is its first — the one at its left,
    a title spanning the row.
    """
    lines, above = [], []
    for row in rows:
        row = [_cell(c) for c in row]
        if row and row[0] and all(c is None for c in row[1:]):
            lines.append(row[0])
            continue
        filled = [c if c is not None else
                  (above[k] if k < len(above) else "")
                  for k, c in enumerate(row)]
        above = filled
        if any(filled):
            lines.append(" | ".join(filled).strip())
    return "\n".join(lines)


def find_tables(path: Path, n_pages: int,
                budget: float = TABLE_BUDGET_S) -> dict[int, list[tuple[Box, str]]]:
    """Page (from 1) → its ruled tables, as ``(box, text)``.

    Nothing when the table reader is not installed or the document cannot be
    read by it: the page is then read as text, as before.
    """
    try:
        import pdfplumber
    except ImportError:
        return {}
    found: dict[int, list[tuple[Box, str]]] = {}
    start = time.monotonic()
    try:
        with pdfplumber.open(str(path)) as pdf:
            for index, page in enumerate(pdf.pages[:n_pages]):
                if time.monotonic() - start > budget:
                    break
                try:
                    if not (page.lines or page.rects):
                        continue
                    tables = []
                    for table in page.find_tables():
                        rows = table.extract()
                        if worth_keeping(rows):
                            text = table_text(rows)
                            if text:
                                tables.append((tuple(table.bbox), text))
                    if tables:
                        found[index + 1] = tables
                finally:
                    page.close()
    except Exception:  # noqa: BLE001 — pdfminer raises anything; the text is still read
        return found
    return found


def _inside(box: Box, area: Box) -> bool:
    cx, cy = (box[0] + box[2]) / 2, (box[1] + box[3]) / 2
    return area[0] <= cx <= area[2] and area[1] <= cy <= area[3]


def _words(text: str) -> set[str]:
    return set(text.replace("|", " ").split())


def replace_blocks(texts: list[str], boxes: list[Box],
                   tables: list[tuple[Box, str]]
                   ) -> tuple[list[str], list[Box], list[bool]]:
    """The blocks of a page with those of each table replaced by the table,
    and which of them are tables.

    A table takes the place of the blocks lying in its box only when they
    hold most of its words: a table whose box does not meet the page's text —
    another coordinate system, a misread — is dropped rather than written
    twice.
    """
    texts, boxes = list(texts), list(boxes)
    is_table = [False] * len(texts)
    for area, text in tables:
        inside = {i for i, b in enumerate(boxes)
                  if not is_table[i] and _inside(b, area)}
        if not inside:
            continue
        held = set().union(*(_words(texts[i]) for i in inside))
        words = _words(text)
        if not words or len(words & held) * 2 < len(words):
            continue
        keep = [i for i in range(len(boxes)) if i not in inside]
        texts = [texts[i] for i in keep] + [text]
        boxes = [boxes[i] for i in keep] + [area]
        is_table = [is_table[i] for i in keep] + [True]
    return texts, boxes, is_table


# ── Tables with their column headers ──────────────────────────────────────
#
# The text of a table, row by row, says "Attack Time | 78 | | 1 | 24" and not
# which cell is the CC and which the NRPN LSB: two readers took the wrong
# column, or the wrong direction, more often than anything else. The
# structure below names every column. It is given beside the text, never in
# it: every cell is still written on the page as it is quoted.

_DIGIT = re.compile(r"\d")
_BORDER = re.compile(r"^\s*\+[-=+]+\+?\s*$")


def structure(rows: list[list[str | None]]) -> dict:
    """``{"title", "header", "rows"}`` of a table read from its rules.

    The title is the leading rows holding a single cell across the width.
    The header is the rows after it with no digit in them, before the first
    row that has one; its cells are joined down each column, a cell merged
    across the row repeating the one at its left. Rows below keep their
    cells, a cell merged down repeating the one above. Without such a row,
    there is no header and every row is a row.
    """
    rows = [[_cell(c) for c in r] for r in rows]
    title = []
    while rows and rows[0] and rows[0][0] and all(c is None for c in rows[0][1:]):
        title.append(rows.pop(0)[0])
    first_data = next((k for k, r in enumerate(rows)
                       if any(c and _DIGIT.search(c) for c in r)), None)
    head = rows[:first_data] if first_data and first_data <= 3 else []
    body = rows[len(head):]
    width = max((len(r) for r in rows), default=0)
    header = [""] * width
    for r in head:
        left = ""
        for k in range(width):
            c = r[k] if k < len(r) else None
            c = left if c is None else c
            left = c
            if c and c not in header[k].split(" / "):
                header[k] = f"{header[k]} / {c}" if header[k] else c
    out, above = [], []
    for r in body:
        filled = [c if c is not None else (above[k] if k < len(above) else "")
                  for k, c in enumerate(r)]
        above = filled
        if any(filled):
            out.append({"cells": filled})
    return {"title": " ".join(title), "header": header if head else [],
            "rows": out}


def tables_of_pdf(path: Path, pages: set[int] | None = None) -> list[dict]:
    """The ruled tables of a PDF with their headers, page by page:
    ``[{"page", "table", "title", "header", "rows"}]``."""
    import pdfplumber
    found = []
    with pdfplumber.open(str(path)) as pdf:
        for index, page in enumerate(pdf.pages):
            if pages is not None and index + 1 not in pages:
                continue
            try:
                if not (page.lines or page.rects):
                    continue
                kept = [t.extract() for t in page.find_tables()]
                for number, rows in enumerate(
                        (r for r in kept if worth_keeping(r)), 1):
                    found.append({"page": index + 1, "table": number,
                                  **structure(rows)})
            finally:
                page.close()
    return found


def tables_of_text(text: str) -> list[dict]:
    """The tables drawn with ``+---+`` and ``|`` in a text file — the MIDI
    implementations of Korg, Roland, Yamaha — with their headers:
    ``[{"line", "table", "title", "header", "rows"}]``, each row with the
    number of its line.

    A table is a run of lines opening with ``+`` or ``|``. Its header is the
    rows between its first two rules, when another rule follows; a header
    spread over several lines is joined down each column.
    """
    tables, run = [], []

    def close():
        if run:
            table = _text_table(run)
            if table:
                tables.append(table)
            run.clear()

    for number, line in enumerate(text.splitlines(), 1):
        if line.lstrip().startswith(("+", "|")):
            run.append((number, line))
        else:
            close()
    close()
    for k, t in enumerate(tables, 1):
        t["table"] = k
    return tables


def _text_table(lines: list[tuple[int, str]]) -> dict | None:
    segments, current = [], []
    for number, line in lines:
        if _BORDER.match(line):
            segments.append(current)
            current = []
        else:
            current.append((number, [" ".join(c.split()) for c in
                                     line.strip().strip("|").split("|")]))
    segments.append(current)
    segments = [s for s in segments if s]
    if not segments:
        return None
    has_header = len(segments) > 1 and _BORDER.match(lines[0][1]) is not None
    head = segments[0] if has_header else []
    body = [r for s in (segments[1:] if has_header else segments) for r in s]
    width = max(len(cells) for s in segments for _, cells in s)
    header = [""] * width
    for _, cells in head:
        for k, c in enumerate(cells):
            if c:
                header[k] = f"{header[k]} {c}" if header[k] else c
    rows = [{"line": number, "cells": cells} for number, cells in body
            if any(cells)]
    if len(rows) < 1 or width < 2:
        return None
    return {"line": lines[0][0], "title": "",
            "header": header if head else [], "rows": rows}

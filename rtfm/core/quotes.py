"""Whether a quotation stands word for word in an indexed document, and where.

An agent that cites a manual — "Modulation depth (CC#01), p. 59" — has to be
checked against the text, and every project that checks it wrote its own
check: the extraction of a book into a formal grammar verifies each of its
quotations on its page, the certification of a device sheet does the same for
each MIDI message. Both need the same answer, from the same text the search
serves: is this quotation on this page, and if not, where is it?

The comparison is word for word. Only the spacing is evened out (line breaks,
runs of blanks, and the `` | `` between the cells of a table row) and the
characters put in one Unicode form, because none of it shows on the page as
text; case, punctuation, hyphens and quotation marks are compared as written. A quotation may run across a page break: it is then on both pages.
"""
from __future__ import annotations

import sqlite3
import unicodedata


def normalize(text: str) -> str:
    """*text* with its spacing evened out — table cell separators count as
    spacing — and its characters in one form."""
    return " ".join(unicodedata.normalize("NFC", text).replace("|", " ").split())


def _units(conn: sqlite3.Connection, slug: str) -> tuple[list[dict], bool]:
    """The chunks of a document in reading order, and whether it has pages:
    a document is cut by page when no chunk has line numbers (PDF, DjVu,
    ebooks), and by line otherwise."""
    rows = conn.execute(
        """SELECT c.content, c.page_start, c.page_end, c.line_start,
                  c.line_end
           FROM chunks c JOIN books b ON c.book_id = b.id
           WHERE b.slug = ?
           ORDER BY c.page_start, COALESCE(c.line_start, 0), c.paragraph""",
        (slug,)).fetchall()
    units = [dict(r) for r in rows]
    return units, not any(u["line_start"] for u in units)


def places(conn: sqlite3.Connection, slug: str, quote: str) -> list[dict]:
    """Every place *quote* stands in the document *slug*, in reading order.

    A place is ``{"pages": [first, …, last]}`` in a paged document, else
    ``{"lines": [first, last]}`` when the document has line numbers, else
    ``{}``.
    """
    wanted = normalize(quote)
    if not wanted:
        return []
    units, paged = _units(conn, slug)
    parts = [normalize(u["content"]) for u in units]
    starts, at = [], 0
    for part in parts:
        starts.append(at)
        at += len(part) + 1
    text = " ".join(parts)
    found, at = [], text.find(wanted)
    while at != -1:
        end = at + len(wanted)
        covered = [u for u, s, part in zip(units, starts, parts)
                   if s < end and s + len(part) > at]
        if paged:
            pages = sorted({p for u in covered
                            for p in range(u["page_start"], u["page_end"] + 1)})
            found.append({"pages": pages})
        else:
            lines = [u["line_start"] for u in covered if u["line_start"]] + \
                [u["line_end"] for u in covered if u["line_end"]]
            found.append({"lines": [min(lines), max(lines)]} if lines else {})
        at = text.find(wanted, at + 1)
    return found


def verify(conn: sqlite3.Connection, slug: str, quote: str,
           page: int | None = None) -> dict:
    """The verdict on *quote* in the document *slug*, on *page* if given.

    ``verdict`` is ``"found"`` (on the page asked, or anywhere when no page
    is asked), ``"elsewhere"`` (in the document, not on that page) or
    ``"absent"``; ``places`` lists where it stands.
    """
    found = places(conn, slug, quote)
    if not found:
        verdict = "absent"
    elif page is None or any(page in p.get("pages", ()) for p in found):
        verdict = "found"
    else:
        verdict = "elsewhere"
    return {"verdict": verdict, "page": page, "places": found}


def _where(place: dict) -> str:
    pages = place.get("pages")
    if pages:
        return (f"page {pages[0]}" if len(pages) == 1
                else f"pages {pages[0]}-{pages[-1]} (across the page break)")
    lines = place.get("lines")
    return f"lines {lines[0]}-{lines[1]}" if lines else "in the document"


def describe(result: dict, name: str, printed=None) -> str:
    """One line saying the verdict, for a person or an agent.

    *printed* turns a file page into the page printed on the document, or
    gives None (see ``citation.printed_page``).
    """
    def page_name(p):
        on_paper = printed(p) if printed else None
        return f"page {p}" + (f" (printed p. {on_paper})" if on_paper else "")

    named = list(dict.fromkeys(_where(p) for p in result["places"]))
    where = ", ".join(named[:10])
    more = len(named) - 10
    if more > 0:
        where += f" and {more} more"
    page = result["page"]
    if result["verdict"] == "found":
        if page is not None:
            return f"✓ Word for word on {page_name(page)} of {name}."
        return f"✓ Word for word in {name}: {where}."
    if result["verdict"] == "elsewhere":
        return (f"✗ Not on {page_name(page)} of {name}. "
                f"Word for word on {where}.")
    return (f"✗ Not word for word anywhere in {name}. Spacing is ignored; "
            f"case, punctuation and hyphens are compared as written.")


def check(conn: sqlite3.Connection, source: str, quote: str,
          page: int | None = None) -> dict:
    """`verify` for the indexed file *source* (a path, as search gives it).

    Adds ``file``, ``quote``, ``printed_page`` (the page printed on the
    document when its card gives the offset) and ``line``, the verdict in
    words. ``verdict`` is ``"unknown"`` when the file is not indexed.
    """
    from rtfm.core import citation
    from rtfm.core.pathresolve import resolve_book_by_path

    book = resolve_book_by_path(conn, source)
    if book is None:
        return {"file": source, "quote": quote, "page": page,
                "verdict": "unknown", "places": [], "printed_page": None,
                "line": f"✗ {source} is not in this index."}
    card = citation.cards_for_slugs(conn, [book["slug"]]).get(book["slug"])
    result = verify(conn, book["slug"], quote, page)
    result.update(file=source, quote=quote,
                  printed_page=citation.printed_page(card, page))
    result["line"] = describe(result, source,
                              lambda p: citation.printed_page(card, p))
    return result


def document_pages(conn: sqlite3.Connection, slug: str
                   ) -> tuple[dict[int, str], int, bool]:
    """The indexed text of a document: page → text, the page count, and
    whether it has pages (otherwise all of it is under page 1).

    The text is the one search serves and `verify` checks: passages of a
    page joined by a blank line, each table row on its own line.
    """
    units, paged = _units(conn, slug)
    pages: dict[int, list[str]] = {}
    for u in units:
        pages.setdefault(u["page_start"] if paged else 1, []).append(u["content"])
    count = conn.execute("SELECT page_count FROM books WHERE slug = ?",
                         (slug,)).fetchone()
    last = max(pages, default=0)
    total = max(last, (count[0] or 0) if count and paged else 0)
    return {p: "\n\n".join(t) for p, t in pages.items()}, total, paged

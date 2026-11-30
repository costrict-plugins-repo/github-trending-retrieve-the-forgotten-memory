"""Passages of a PDF are named after its bookmarks, not "Page 59"."""
from __future__ import annotations

from rtfm.parsers.pdf import pages_to_chunks, sections_from_outline

OUTLINE = [
    (0, "Introduction", 0),
    (0, "Global Parameters", 4),
    (1, "MIDI  Parameters", 5),
    (2, "MIDI DUMP RX", 7),
    (1, "System", None),          # leads nowhere, still names its children
    (2, "Memory protect", 9),
    (0, "Appendix", 99),          # beyond the last page
]


def test_a_page_takes_the_last_bookmark_opened_on_or_before_it():
    s = sections_from_outline(OUTLINE, 11)
    assert s[1] == "Introduction"
    assert s[5] == "Global Parameters"
    assert s[6] == s[7] == "Global Parameters > MIDI Parameters"
    assert s[8] == "Global Parameters > MIDI Parameters > MIDI DUMP RX"
    assert s[10] == s[11] == "Global Parameters > System > Memory protect"


def test_a_page_opening_several_sections_names_them_all():
    s = sections_from_outline([(0, "APPENDIX B: MIDI", 0),
                               (1, "B.5 AMP", 1), (1, "B.6 LFO", 1),
                               (1, "B.7 FX", 1), (1, "B.8 MISC", 2)], 3)
    assert s[2] == "APPENDIX B: MIDI > B.5 AMP, B.6 LFO, B.7 FX"
    assert s[3] == "APPENDIX B: MIDI > B.8 MISC"


def test_pages_before_the_first_bookmark_have_none():
    assert sections_from_outline([(0, "Body", 3)], 5) == {
        4: "Body", 5: "Body"}
    assert sections_from_outline([], 5) == {}


def test_bookmarks_out_of_page_order_are_placed_by_page():
    s = sections_from_outline([(0, "B", 5), (0, "A", 0)], 7)
    assert s[1] == "A" and s[6] == "B"


def test_the_passage_carries_its_section_or_its_page():
    pages = [{"page": 6, "text": "Receives program change.",
              "section": "Global Parameters > MIDI Parameters"},
             {"page": 7, "text": "Front panel."}]
    titles = [c.chapter_title for c in pages_to_chunks(pages, "v", "V", "v.pdf")]
    assert titles == ["Global Parameters > MIDI Parameters", "Page 7"]


def test_expand_reaches_a_page_by_its_number(tmp_path, monkeypatch):
    from rtfm import mcp
    from rtfm.core.library import Library
    lib = Library(tmp_path / "library.db")
    pages = [{"page": n, "text": f"Text of page {n}. " * 5,
              "section": "MIDI Parameters"} for n in (6, 7)]
    lib.ingest_chunks(pages_to_chunks(pages, "v", "Virus", "v.pdf"))
    monkeypatch.setattr(mcp, "_get_library", lambda project=None: lib)
    monkeypatch.setattr(mcp, "_expand_freshness", lambda *a: (None, False))
    out = mcp.rtfm_expand("v.pdf", target="Page 7")
    assert "Text of page 7" in out and "Text of page 6" not in out
    lib.close()

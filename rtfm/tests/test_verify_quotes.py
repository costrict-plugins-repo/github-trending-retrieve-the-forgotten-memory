"""Whether a quotation stands word for word on its page of an indexed file.

Two projects checked their quotations against a manual each with its own
code; the index already holds the text page by page, so it answers.
"""
from __future__ import annotations

import json
import subprocess
import sys

import pytest

from rtfm.core import citation, quotes
from rtfm.core.library import Library
from rtfm.core.models import Chunk
from rtfm.parsers.pdf import pages_to_chunks

PAGES = [
    {"page": 58, "text": "Control change messages\n\nThe knobs send CC."},
    {"page": 59, "text": "BANK SIDE key\n\nModulation depth (CC#01) "
                         "[Bn, 01, vv] sets how deep the\nvibrato goes"},
    {"page": 60, "text": "when the wheel is up. ON/OFF 00(00) 02(02)"},
]


@pytest.fixture
def manual(tmp_path):
    lib = Library(tmp_path / "library.db")
    lib.ingest_chunks(pages_to_chunks(PAGES, "mk", "microKORG",
                                      "korg/microKORG_OM_E2.pdf"),
                      corpus="notices")
    lib.ingest_chunks([Chunk(
        id="notes-1", content="# Notes\n\nThe filter opens.",
        book_title="Notes", book_slug="notes", book_file="notes.md",
        page_start=1, page_end=1, line_start=3, line_end=4)],
        corpus="notices")
    citation.put(lib._get_conn(), {"file": "korg/microKORG_OM_E2.pdf",
                                   "author": "Korg", "title": "microKORG",
                                   "extra": {"page_offset": 6}},
                 corpus="notices")
    yield lib
    lib.close()


def _check(lib, quote, page=None, source="korg/microKORG_OM_E2.pdf"):
    return quotes.check(lib._get_conn(), source, quote, page)


def test_a_quotation_on_its_page_is_found(manual):
    r = _check(manual, "Modulation depth (CC#01) [Bn, 01, vv]", 59)
    assert r["verdict"] == "found"
    assert r["printed_page"] == 53
    assert "page 59 (printed p. 53)" in r["line"]


def test_line_breaks_and_runs_of_blanks_do_not_count(manual):
    r = _check(manual, "sets how deep  the vibrato\ngoes", 59)
    assert r["verdict"] == "found"


def test_a_short_heading_is_on_its_page(manual):
    assert _check(manual, "BANK SIDE key", 59)["verdict"] == "found"


def test_on_another_page_it_says_which(manual):
    r = _check(manual, "ON/OFF 00(00) 02(02)", 59)
    assert r["verdict"] == "elsewhere"
    assert r["places"] == [{"pages": [60]}]
    assert "Word for word on page 60" in r["line"]


def test_a_quotation_across_the_page_break_is_on_both_pages(manual):
    r = _check(manual, "the vibrato goes when the wheel is up", 60)
    assert r["verdict"] == "found"
    assert r["places"] == [{"pages": [59, 60]}]


def test_case_and_punctuation_count(manual):
    assert _check(manual, "modulation depth (cc#01)", 59)["verdict"] == "absent"
    assert _check(manual, "Modulation depth CC#01", 59)["verdict"] == "absent"


def test_without_a_page_anywhere_in_the_file_will_do(manual):
    r = _check(manual, "The knobs send CC.")
    assert r["verdict"] == "found"
    assert r["places"] == [{"pages": [58]}]


def test_a_file_without_pages_answers_with_lines(manual):
    r = _check(manual, "The filter opens.", source="notes.md")
    assert r["verdict"] == "found"
    assert r["places"] == [{"lines": [3, 4]}]


def test_a_file_not_indexed_is_said(manual):
    r = _check(manual, "anything", source="nowhere.pdf")
    assert r["verdict"] == "unknown"
    assert "not in this index" in r["line"]


def test_the_command_checks_a_list_and_fails_on_a_miss(manual, tmp_path):
    asked = tmp_path / "asked.json"
    asked.write_text(json.dumps([
        {"file": "korg/microKORG_OM_E2.pdf", "quote": "BANK SIDE key",
         "page": 59},
        {"file": "korg/microKORG_OM_E2.pdf", "quote": "RANGE 00(00) 03(03)",
         "page": 60},
    ]), encoding="utf-8")
    run = subprocess.run(
        [sys.executable, "-m", "rtfm.cli", "verify", "--from", str(asked),
         "--format", "json", "--db", str(manual.db_path)],
        check=False, capture_output=True, text=True)
    assert run.returncode == 1, run.stderr
    verdicts = [r["verdict"] for r in json.loads(run.stdout)]
    assert verdicts == ["found", "absent"]


def test_the_agents_tool_answers_in_one_line(manual, monkeypatch):
    from rtfm import mcp
    monkeypatch.setattr(mcp, "_get_library", lambda project=None: manual)
    out = mcp.rtfm_verify("korg/microKORG_OM_E2.pdf", "BANK SIDE key", "59")
    assert out.startswith("✓ Word for word on page 59")


def test_a_page_holding_it_twice_is_named_once(manual):
    r = _check(manual, "CC", 60)
    assert r["line"].count("page 58") == 1


def test_the_cells_of_a_table_row_read_as_one_line(tmp_path):
    lib = Library(tmp_path / "t.db")
    lib.ingest_chunks(pages_to_chunks(
        [{"page": 90, "text": "Attack Time | 78 | | 1 | 24"}],
        "dt", "Digitakt", "dt.pdf"))
    r = quotes.check(lib._get_conn(), "dt.pdf", "Attack Time 78", 90)
    assert r["verdict"] == "found"
    lib.close()


def test_export_writes_pages_apart_and_keeps_their_numbers(tmp_path):
    lib = Library(tmp_path / "e.db")
    lib.ingest_chunks(pages_to_chunks(
        [{"page": 1, "text": "Front panel"},
         {"page": 3, "text": "Attack Time | 78 | | 1 | 24\n\nHold Time | 79"}],
        "dt", "Digitakt", "dt.pdf"))
    lib.close()
    out = tmp_path / "dt.txt"
    run = subprocess.run(
        [sys.executable, "-m", "rtfm.cli", "export", "dt.pdf", "-o", str(out),
         "--db", str(tmp_path / "e.db")],
        check=False, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    pages = out.read_text(encoding="utf-8").split("\f")
    assert [p.strip() for p in pages] == [
        "Front panel", "", "Attack Time | 78 | | 1 | 24\n\nHold Time | 79"]

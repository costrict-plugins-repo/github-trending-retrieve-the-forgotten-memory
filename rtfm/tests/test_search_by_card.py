"""A search narrowed to the documents whose card holds given values, and
answering with the card of each document it finds.

A corpus of manufacturers' manuals is searched for one device at a time —
"Korg / minilogue xd / firmware 2.10" — and what is found is cited as
"manual E3, p. 42". The cards held those facts; the search could neither
filter on them nor say which edition a passage came from.
"""
from __future__ import annotations

import json
import os
from types import SimpleNamespace
from unittest.mock import patch

import pytest

from rtfm.core import citation
from rtfm.core.library import Library

TEXT = "Program change messages select a patch. " * 20


@pytest.fixture
def manuals(tmp_path):
    for brand, model in (("korg", "microkorg"), ("elektron", "octatrack")):
        (tmp_path / brand).mkdir()
        (tmp_path / brand / f"{model}.md").write_text(
            f"# {model}\n\n{TEXT}\n", encoding="utf-8")
    db = tmp_path / "library.db"
    lib = Library(db)
    lib.sync(root=tmp_path, corpus="notices", extensions={".md"},
             generate_embeddings=False)
    conn = lib._get_conn()
    citation.put(conn, {"file": "korg/microkorg.md", "author": "Korg",
                        "title": "microKORG Owner's Manual", "edition": "E2",
                        "extra": {"brand": "Korg", "model": "microKORG",
                                  "firmware": "", "page_offset": 6}},
                 corpus="notices")
    citation.put(conn, {"file": "elektron/octatrack.md", "author": "Elektron",
                        "title": "Octatrack MKII User Manual",
                        "edition": "OS 1.40C",
                        "extra": {"brand": "Elektron",
                                  "model": ["Octatrack", "Octatrack MKII"],
                                  "firmware": "1.40C"}},
                 corpus="notices")
    lib.close()
    return db


def _slugs(db, where):
    lib = Library(db)
    try:
        return citation.slugs_matching(lib._get_conn(),
                                       citation.parse_where(where))
    finally:
        lib.close()


def test_a_filter_keeps_only_the_documents_whose_card_holds(manuals):
    assert len(_slugs(manuals, "brand=korg")) == 1
    assert len(_slugs(manuals, "brand=Elektron, firmware=1.40c")) == 1
    assert _slugs(manuals, "brand=Korg, model=Octatrack") == []


def test_one_manual_for_several_models_answers_to_each(manuals):
    assert _slugs(manuals, "model=Octatrack MKII") == \
        _slugs(manuals, "model=octatrack")


def test_a_pair_without_equals_is_refused_not_widened():
    with pytest.raises(citation.InvalidCard):
        citation.parse_where("brand Korg")


def test_a_filter_matching_nothing_finds_nothing(manuals):
    lib = Library(manuals)
    try:
        assert len(lib.search("program", book=[])) == 0
        assert len(lib.search("program", book=_slugs(manuals, "brand=Korg"))) > 0
    finally:
        lib.close()


def test_the_printed_page_follows_the_cards_offset():
    card = {"extra": {"page_offset": 6}}
    assert citation.printed_page(card, 48) == 42
    assert citation.printed_page({"extra": {}}, 48) is None
    assert citation.printed_page(card, 3) is None   # front matter


def test_the_agents_search_filters_and_names_the_edition(manuals):
    import rtfm.mcp as mcp_mod
    with patch.dict(os.environ, {"RTFM_DB": str(manuals)}):
        mcp_mod._library = None
        try:
            out = mcp_mod.rtfm_search("program change", where="brand=Korg")
            assert "microkorg.md" in out and "octatrack" not in out
            assert "card: Korg — microKORG Owner's Manual · E2" in out
            assert "page_offset" not in out
            none = mcp_mod.rtfm_search("program change", where="brand=Moog")
            assert none.startswith("No indexed document has a card")
        finally:
            mcp_mod._library = None


def test_the_command_hands_the_card_with_each_result(manuals, capsys):
    from rtfm.cli import cmd_search
    cmd_search(SimpleNamespace(
        db=str(manuals), query="program change", limit=5, corpus=None,
        book=None, where="model=octatrack", format="json", max_chars=8000))
    data = json.loads(capsys.readouterr().out)
    assert data["results"]
    assert {r["card"]["edition"] for r in data["results"]} == {"OS 1.40C"}

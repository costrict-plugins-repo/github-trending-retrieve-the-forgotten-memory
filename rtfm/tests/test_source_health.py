"""A search says so when a folder its index follows has gone or emptied.

A project renamed or moved left its index following the old path: searches
kept answering from content frozen the day of the move, unnoticed — one
project for four days of agents' work, another down to 4 files.
"""
import json
import os
from unittest.mock import patch

from rtfm.core.library import Library
from rtfm.core.source_health import abandoned_sources


def _project(tmp_path, source):
    root = tmp_path / "projet"
    (root / ".rtfm").mkdir(parents=True)
    (root / ".rtfm" / "config.json").write_text(json.dumps(
        {"sources": [{"path": str(source), "corpus": "default"}]}))
    return root


def test_a_folder_that_no_longer_exists_is_named(tmp_path):
    root = _project(tmp_path, tmp_path / "ancien-nom")
    assert abandoned_sources(root) == [(str(tmp_path / "ancien-nom"),
                                        "no longer exists")]


def test_a_folder_left_with_only_hidden_entries_is_named(tmp_path):
    old = tmp_path / "ancien"
    (old / ".obsidian").mkdir(parents=True)
    (old / ".rtfm").mkdir()
    root = _project(tmp_path, old)
    assert abandoned_sources(root) == [(str(old), "is empty")]


def test_a_followed_folder_with_files_is_fine(tmp_path):
    src = tmp_path / "vivant"
    src.mkdir()
    (src / "notes.md").write_text("x")
    assert abandoned_sources(_project(tmp_path, src)) == []


def test_without_declared_sources_nothing_is_said(tmp_path):
    root = tmp_path / "projet"
    (root / ".rtfm").mkdir(parents=True)
    assert abandoned_sources(root) == []


def test_the_agents_search_carries_the_warning(tmp_path):
    root = _project(tmp_path, tmp_path / "ancien-nom")
    db = root / ".rtfm" / "library.db"
    Library(db).close()
    import rtfm.mcp as mcp_mod
    with patch.dict(os.environ, {"RTFM_DB": str(db)}):
        mcp_mod._library = None
        try:
            out = mcp_mod.rtfm_search("anything")
            assert out.startswith("⚠ The folder this index follows no longer exists")
            assert "rtfm remove" in out
        finally:
            mcp_mod._library = None

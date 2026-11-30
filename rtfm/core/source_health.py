"""Say so when a directory an index follows has gone or emptied.

A project renamed or moved leaves its index following the old path. Nothing
fails: searches keep answering, from content frozen the day of the move.
Three projects ran that way unnoticed — one for four days of agents' work,
one down to 4 files of several hundred. The search now says it out loud.
"""
from __future__ import annotations

import os
from pathlib import Path


def abandoned_sources(project_root: Path | str) -> list[tuple[str, str]]:
    """``(path, why)`` for each declared source that is gone, or holds
    nothing but hidden entries (what a moved project leaves behind: an
    editor's or a tool's own folders)."""
    from rtfm.config import load_config

    try:
        sources = load_config(Path(project_root)).get("sources") or []
    except Exception:
        return []
    found: list[tuple[str, str]] = []
    for src in sources:
        if not isinstance(src, dict) or not src.get("path"):
            continue
        path = os.path.expanduser(str(src["path"]))
        if not os.path.isdir(path):
            found.append((path, "no longer exists"))
            continue
        try:
            visible = any(not name.startswith(".") for name in os.listdir(path))
        except OSError:
            continue
        if not visible:
            found.append((path, "is empty"))
    return found


def warning(project_root: Path | str) -> str:
    """The lines to put before an answer, or ``""`` when all is well."""
    lines = [
        f"⚠ The folder this index follows {why}: {path} — was the project "
        f"moved or renamed? Results come from what was indexed before. Fix: "
        f"`rtfm add <new folder>` then `rtfm remove {path}`."
        for path, why in abandoned_sources(project_root)]
    return "\n".join(lines)

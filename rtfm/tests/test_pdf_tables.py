"""Ruled tables of a PDF are read row by row, their columns kept."""
from __future__ import annotations

from rtfm.parsers._chunking import merge_short_paragraphs, split_into_paragraphs
from rtfm.parsers._tables import replace_blocks, table_text, worth_keeping
from rtfm.parsers.pdf import page_text_in_reading_order

CHART = [
    ["AMP", None, None],
    ["Parameter", "CC MSB", "NRPN LSB"],
    ["Attack Time", "78", "24"],
    ["Hold\nTime", "79", "25"],
]


def test_rows_are_lines_and_cells_are_kept_apart():
    assert table_text(CHART) == ("AMP\nParameter | CC MSB | NRPN LSB\n"
                                 "Attack Time | 78 | 24\nHold Time | 79 | 25")


def test_a_cell_merged_down_repeats_on_each_row():
    rows = [["OSC 1", "Wave", "CC#77"], [None, "Control1", "CC#14"]]
    assert table_text(rows).splitlines()[1] == "OSC 1 | Control1 | CC#14"


def test_frames_and_empty_grids_are_not_tables():
    assert not worth_keeping([["", None], ["", ""]])
    assert not worth_keeping([["A note in a box"]])
    assert not worth_keeping([["a", "", "", ""], ["", "", "", ""]])
    assert worth_keeping(CHART)


def _page(blocks):
    return {"bbox": [0, 0, 600, 800], "blocks": [
        {"bbox": box, "lines": [{"spans": [{"text": text}]}]}
        for box, text in blocks]}


def test_the_table_takes_the_place_of_its_blocks():
    page = _page([((50, 50, 550, 80), "B.5 AMP PARAMETERS"),
                  ((50, 100, 150, 120), "Attack Time Hold Time"),
                  ((200, 100, 250, 120), "78 79"),
                  ((300, 100, 350, 120), "24 25"),
                  ((50, 400, 550, 420), "B.6 LFO PARAMETERS")])
    table = ((40, 90, 560, 130), table_text(CHART[2:]))
    text = page_text_in_reading_order(page, [table])
    rows = merge_short_paragraphs(split_into_paragraphs(text))[0].split("\n\n")
    assert rows == ["B.5 AMP PARAMETERS", "Attack Time | 78 | 24",
                    "Hold Time | 79 | 25", "B.6 LFO PARAMETERS"]


def test_a_table_off_the_page_text_is_not_written_twice():
    texts, _, is_table = replace_blocks(
        ["Front panel"], [(0, 0, 100, 20)],
        [((300, 300, 400, 400), "Attack Time | 78")])
    assert texts == ["Front panel"] and is_table == [False]
    texts, _, is_table = replace_blocks(
        ["Front panel"], [(0, 0, 100, 20)],
        [((0, 0, 200, 40), "Attack Time | 78")])
    assert texts == ["Front panel"] and is_table == [False]


def test_the_header_names_every_column():
    from rtfm.parsers._tables import structure
    t = structure(CHART)
    assert t["title"] == "AMP"
    assert t["header"] == ["Parameter", "CC MSB", "NRPN LSB"]
    assert [r["cells"] for r in t["rows"]] == [
        ["Attack Time", "78", "24"], ["Hold Time", "79", "25"]]


def test_a_header_cell_across_columns_names_each_of_them():
    from rtfm.parsers._tables import structure
    t = structure([["", "Value", None], ["", "transmitted", "received"],
                   ["ON/OFF", "0: OFF, 127: ON", "0...63: OFF"]])
    assert t["header"] == ["", "Value / transmitted", "Value / received"]


def test_without_a_row_of_numbers_there_is_no_header():
    from rtfm.parsers._tables import structure
    t = structure([["Wave", "Saw"], ["Mode", "Poly"]])
    assert t["header"] == [] and len(t["rows"]) == 2


TEXT_CHART = """\
 *2 : Non Registered Parameter Number (NRPN)
+---------+-----------------------------+------------------------+
| MSB LSB |       Parameter             | Data Entry(MSB) Value  |
| [H] [H] |                             |                        |
+---------+-----------------------------+------------------------+
| 00  02  | Arpeggio On/Off             | 00~3F/40~7F:OFF/ON     |
| 00  03  | Arpeggio Octaves            | 00~03      :1~4 Oct.   |
+---------+-----------------------------+------------------------+

 *2-1 : 00~15 : Up
"""


def test_a_text_table_gives_its_header_and_the_line_of_each_row():
    from rtfm.parsers._tables import tables_of_text
    [t] = tables_of_text(TEXT_CHART)
    assert t["line"] == 2 and t["table"] == 1
    assert t["header"] == ["MSB LSB [H] [H]", "Parameter",
                           "Data Entry(MSB) Value"]
    assert t["rows"][1] == {"line": 7, "cells": [
        "00 03", "Arpeggio Octaves", "00~03 :1~4 Oct."]}


def test_the_command_lists_the_tables_of_a_text_file(tmp_path):
    import json
    import subprocess
    import sys
    f = tmp_path / "imp.txt"
    f.write_text(TEXT_CHART, encoding="utf-8")
    run = subprocess.run([sys.executable, "-m", "rtfm.cli", "tables", str(f),
                          "-f", "json", "--db", str(tmp_path / "x.db")],
                         check=False, capture_output=True, text=True)
    assert run.returncode == 0, run.stderr
    assert json.loads(run.stdout)[0]["rows"][0]["cells"][1] == "Arpeggio On/Off"

"""The blocks of a PDF page come back in the order a reader takes them.

A manual in two columns came out right column first, a figure's labels in
the middle of a paragraph: 14 quotations out of 81 matched the printed page
word for word.
"""
from rtfm.parsers._reading_order import reading_order

W = 600.0


def _read(blocks):
    boxes = [b[1] for b in blocks]
    return [blocks[i][0] for i in reading_order(boxes, W)]


def test_two_columns_are_read_one_after_the_other():
    blocks = [("right-1", (320, 50, 560, 100)), ("left-1", (40, 50, 280, 100)),
              ("right-2", (320, 110, 560, 160)), ("left-2", (40, 110, 280, 160))]
    assert _read(blocks) == ["left-1", "left-2", "right-1", "right-2"]


def test_a_title_across_the_columns_comes_first():
    blocks = [("right", (320, 80, 560, 300)), ("title", (40, 20, 560, 50)),
              ("left", (40, 80, 280, 300))]
    assert _read(blocks) == ["title", "left", "right"]


def test_a_band_across_the_columns_divides_the_page():
    blocks = [("top-right", (320, 20, 560, 100)), ("top-left", (40, 20, 280, 100)),
              ("figure", (40, 120, 560, 200)),
              ("low-right", (320, 220, 560, 300)), ("low-left", (40, 220, 280, 300))]
    assert _read(blocks) == ["top-left", "top-right", "figure",
                             "low-left", "low-right"]


def test_a_page_number_in_the_margin_is_not_a_column():
    blocks = [("right", (320, 50, 560, 300)), ("left", (40, 50, 280, 300)),
              ("number", (580, 800, 590, 810))]
    assert _read(blocks)[:2] == ["left", "right"]


def test_the_narrow_columns_of_a_table_are_read_row_by_row():
    blocks = [("r1c2", (200, 50, 260, 60)), ("r1c1", (40, 50, 100, 60)),
              ("r2c1", (40, 70, 100, 80)), ("r2c2", (200, 70, 260, 80))]
    assert _read(blocks) == ["r1c1", "r1c2", "r2c1", "r2c2"]


def test_a_single_column_keeps_its_order():
    blocks = [("b", (40, 120, 560, 160)), ("a", (40, 50, 560, 100))]
    assert _read(blocks) == ["a", "b"]

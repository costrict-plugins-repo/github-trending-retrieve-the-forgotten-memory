"""Put the text blocks of a PDF page back in reading order.

A PDF stores text in whatever order its producer wrote it, and a manual in
two columns often comes out right column first, a figure's labels in the
middle of a paragraph, the page number on top. Read that way, a page of a
synthesizer's manual yielded passages that matched the printed page word for
word in 14 quotations out of 81.

Every block comes with its box on the page, so the order can be rebuilt the
way a reader goes: a recursive cut along the white space. Where a vertical
gutter runs through the whole region, the region splits into columns, read
left to right; otherwise a horizontal gap splits it into bands, read top to
bottom; each part is cut again. A gutter only counts between wide columns:
the narrow columns of a table are read row by row, as a table is.
"""
from __future__ import annotations

from typing import Sequence

Box = tuple[float, float, float, float]  # x0, y0, x1, y1 — y grows downwards

#: A column narrower than this share of the page is a table cell or a figure
#: label, never a text column.
MIN_COLUMN_SHARE = 0.25
#: The narrowest white space taken as a gutter between columns, in points.
MIN_GUTTER = 6.0


def _gaps(intervals: list[tuple[float, float]], min_gap: float
          ) -> list[float]:
    """Cut positions in the middle of every free stretch between intervals."""
    cuts: list[float] = []
    intervals = sorted(intervals)
    reach = intervals[0][1]
    for lo, hi in intervals[1:]:
        if lo - reach >= min_gap:
            cuts.append((reach + lo) / 2)
        reach = max(reach, hi)
    return cuts


def _split(idx: list[int], boxes: Sequence[Box], cuts: list[float],
           axis: int) -> list[list[int]]:
    groups: list[list[int]] = [[] for _ in range(len(cuts) + 1)]
    for i in idx:
        mid = (boxes[i][axis] + boxes[i][axis + 2]) / 2
        groups[sum(1 for c in cuts if mid > c)].append(i)
    return [g for g in groups if g]


def _columns(idx: list[int], boxes: Sequence[Box], page_width: float
             ) -> tuple[list[float], list[list[int]]] | None:
    """The gutters splitting *idx* into wide columns, and the columns."""
    cuts = _gaps([(boxes[i][0], boxes[i][2]) for i in idx], MIN_GUTTER)
    # A gap that only sets a page number or a margin note apart is not a
    # gutter: drop the cuts around anything too narrow to be a column.
    while cuts:
        groups = _split(idx, boxes, cuts, 0)
        if len(groups) != len(cuts) + 1:
            return None
        widths = [max(boxes[i][2] for i in g) - min(boxes[i][0] for i in g)
                  for g in groups]
        narrow = next((k for k, w in enumerate(widths)
                       if w < MIN_COLUMN_SHARE * page_width), None)
        if narrow is None:
            return cuts, groups
        # Merge it with the neighbour across the smaller gap.
        if narrow == 0:
            del cuts[0]
        elif narrow == len(groups) - 1:
            del cuts[-1]
        else:
            left = min(boxes[i][0] for i in groups[narrow]) - \
                max(boxes[i][2] for i in groups[narrow - 1])
            right = min(boxes[i][0] for i in groups[narrow + 1]) - \
                max(boxes[i][2] for i in groups[narrow])
            del cuts[narrow - 1 if left <= right else narrow]
    return None


def _order(idx: list[int], boxes: Sequence[Box], page_width: float
           ) -> list[int]:
    if len(idx) <= 1:
        return idx
    # Columns first: a gutter running through the whole region.
    found = _columns(idx, boxes, page_width)
    if found:
        return [i for g in found[1] for i in _order(g, boxes, page_width)]
    # A title or a figure across the columns hides the gutter. Look for it
    # among the narrower blocks; the blocks across it then divide the page
    # into stretches, each read column by column, in turn.
    span = max(boxes[i][2] for i in idx) - min(boxes[i][0] for i in idx)
    narrow = [i for i in idx if boxes[i][2] - boxes[i][0] < 0.6 * span]
    found = _columns(narrow, boxes, page_width) if len(narrow) > 1 else None
    if found:
        cuts = found[0]
        across = sorted((i for i in idx
                         if any(boxes[i][0] < c < boxes[i][2] for c in cuts)),
                        key=lambda i: boxes[i][1])
        if across:
            rest = [i for i in idx if i not in set(across)]
            out: list[int] = []
            for a in across:
                mid = (boxes[a][1] + boxes[a][3]) / 2
                above = [i for i in rest
                         if (boxes[i][1] + boxes[i][3]) / 2 < mid]
                out += _order(above, boxes, page_width) + [a]
                rest = [i for i in rest if i not in set(above)]
            return out + _order(rest, boxes, page_width)
    # Then bands: a horizontal gap across the whole region.
    cuts = _gaps([(boxes[i][1], boxes[i][3]) for i in idx], 0.5)
    if cuts:
        groups = _split(idx, boxes, cuts, 1)
        if len(groups) > 1:
            return [i for g in groups for i in _order(g, boxes, page_width)]
    # Nothing to cut along: top to bottom, then left to right.
    return sorted(idx, key=lambda i: (round(boxes[i][1]), boxes[i][0]))


def reading_order(boxes: Sequence[Box], page_width: float) -> list[int]:
    """Indexes of *boxes* in the order a reader takes them."""
    return _order(list(range(len(boxes))), boxes, page_width)

"""A selection pattern compares the extension without case.

``*.pdf`` left a manual named ``A3000E.PDF`` out of an index of manuals:
nobody writes that pattern meaning "lower-case PDFs only".
"""
from rtfm.core.sync import _matches_pattern


def test_the_extension_is_compared_without_case():
    assert _matches_pattern("A3000E.PDF", "yamaha/A3000E.PDF", "*.pdf")
    assert _matches_pattern("a.pdf", "x/a.pdf", "*.PDF")
    assert _matches_pattern("A3000E.PDF", "yamaha/A3000E.PDF", "yamaha/*.pdf")


def test_the_rest_of_the_pattern_keeps_its_case():
    assert not _matches_pattern("minilogue.pdf", "korg/minilogue.pdf", "Mini*.pdf")
    assert _matches_pattern("Minilogue.PDF", "korg/Minilogue.PDF", "Mini*.pdf")

"""Board outlines, which file holds them, and the boards of a panel."""
import math

import pytest

from gerber_text import OUTLINE, board, flash, gerber, line, rect, region, xy  # noqa: F401 (board is a fixture)
from jlcq.detect import detect, pcb_fields


# ---- round and curved outlines

@pytest.mark.parametrize("start", [0, 11.25])
def test_round_outline(board, start):
    a = math.radians(start)
    x, y, r = 60 + 51.5 * math.cos(a), 60 + 51.5 * math.sin(a), 51.5
    circle = f"G75*\nD10*\n{xy(x, y)}D02*\nG03{xy(x, y)}I{round((60 - x) * 1e6)}J{round((60 - y) * 1e6)}D01*\n"
    assert board(gko=gerber(circle, "C,0.1")).fields["size"] == "103x103"


def kicad(tmp_path, *items):
    path = tmp_path / "b.kicad_pcb"
    path.write_text('(kicad_pcb (version 20241229) (layers (0 "F.Cu" signal) (2 "B.Cu" signal))\n' + "\n".join(items) + ")")
    rep = detect([path])
    rep.fields = pcb_fields(rep)
    return rep


def test_curved_design_outlines(tmp_path):
    edge = '(layer "Edge.Cuts"))'
    ends = [f"(gr_line (start 0 {y}) (end {x} {y}) {edge}" for x, y in ((60, 0), (60, 40))]
    left = f"(gr_line (start 0 0) (end 0 40) {edge}"
    curve = f"(gr_curve (pts (xy 60 0) (xy 120 0) (xy 120 40) (xy 60 40)) {edge}"
    assert kicad(tmp_path, *ends, left, curve).fields["size"] == "105x40"
    arc = "(arc (start 60 0) (mid 80 20) (end 60 40))"
    assert kicad(tmp_path, f"(gr_poly (pts (xy 0 0) {arc} (xy 0 40)) {edge}").fields["size"] == "80x40"
    # KiCad 5: centre, first point and angle
    c = math.sqrt(.5) * 20
    old = f"(gr_arc (start 60 20) (end {60 + c} {20 - c}) (angle 90) {edge}"
    assert kicad(tmp_path, *ends, left, old).fields["size"] == "80x40"


# ---- the file that holds the outline

def test_one_outline_file(board):
    outline = lambda w, h: gerber(line(rect(0, 0, w, h)), "C,0.1")
    pour = gerber(region(rect(.3, .3, 59.7, 39.7)), "C,0.1")
    twice = board(gm1=OUTLINE, gtl=pour, gbl=pour)                 # Altium often writes .GKO and .GM1
    assert twice.fields["size"] == "60x40" and not twice.fields.get("edge_plating")
    assert not any("outline" in w for w in twice.warnings)
    rep = board(gko=outline(90, 70), gm1=OUTLINE, gm15=outline(220, 150))
    assert rep.fields["size"] == "60x40"
    assert any("b.gm1 (60x40 mm), ignoring b.gm15 (220x150 mm), b.gko (90x70 mm)" in w for w in rep.warnings)
    rep = board(gm=outline(90, 70), gm3=OUTLINE)
    assert rep.fields["size"] == "60x40"
    rep = board(gm2=gerber(line([(0, 0), (60, 0), (60, 60)]), "C,0.1"))       # a dimension line, not an outline
    assert rep.fields["size"] == "60x40" and any("b.gm2 (60x60 mm)" in w for w in rep.warnings)
    rep = board(gm1=outline(90, 70), gko="%TF.FileFunction,Profile,NP*%\n" + OUTLINE)
    assert rep.fields["size"] == "60x40"


def test_part_bodies_are_not_the_outline(board):
    """Altium's .GM13 and .GM15 hold the parts' bodies and courtyards: closed lines, but not around the board."""
    parts = [(8 + 11 * i, 8 + 8 * j) for i in range(5) for j in range(4)]
    boxes = lambda r: gerber("".join(line(rect(x - r, y - r, x + r, y + r)) for x, y in parts), "C,0.1")
    cu = gerber(flash([(x + d, y) for x, y in parts for d in (-1, 1)]), "R,1X1")
    gap = gerber(line(rect(0, 0, 60, 40)[:-1] + [(0, 1)]), "C,0.1")
    two = gerber(line(rect(0, 0, 29, 40)) + line(rect(31, 0, 60, 40)), "C,0.1")
    for outline, boards in (OUTLINE, None), (gap, None), (two, 2):
        rep = board(gko=outline, gm13=boxes(2), gm15=boxes(3), gtl=cu)
        assert (rep.fields["size"], rep.facts.get("boards_in_file")) == ("60x40", boards)
        assert any("read from b.gko" in w and "b.gm13" in w and "b.gm15" in w for w in rep.warnings)


def test_lines_of_no_length_are_not_boards(board):
    dots = "".join(line([(60, y)] * 5) for y in (10, 20, 30))
    rep = board(gko=gerber(line(rect(0, 0, 60, 40)) + dots, "C,0.1"))
    assert rep.fields["size"] == "60x40" and "designs" not in rep.fields and "boards_in_file" not in rep.facts


def test_missing_outline(board):
    rep = board(gko=None, gtl=gerber(region(rect(1, 1, 9, 9)), "C,0.1"))
    assert "size" not in rep.fields
    assert ["set pcb.size" in w for w in rep.warnings if "outline" in w or "size" in w] == [True]

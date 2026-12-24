"""Board outlines, which file holds them, and the boards of a panel."""
import math

import pytest

from gerber_text import board, gerber, xy  # noqa: F401 (board is a fixture)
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

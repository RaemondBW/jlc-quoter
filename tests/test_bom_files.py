"""BOM and placement files as CAD tools write them."""
import pytest

from jlcq import bom, params
from jlcq.placements import Placement, read_cpl


@pytest.fixture(scope="module")
def p():
    return params.plain(params.load())


@pytest.fixture
def analyze(tmp_path, p):
    """analyze(BOM text or bytes, boards, cpl=CPL text, **options)"""
    def run(text, boards=5, db=None, cpl=None, **kw):
        f = tmp_path / "bom.csv"
        f.write_bytes(text if isinstance(text, bytes) else text.encode())
        if cpl:
            (tmp_path / "cpl.csv").write_text(cpl)
        return bom.analyze(f, boards, p, db, tmp_path / "cpl.csv" if cpl else None, **kw)
    return run


# --- file formats ---

ROWS = 'Comment,Designator,Footprint,LCSC Part #\n10k±1%,"R1,R2",0402,C25744\n'


@pytest.mark.parametrize("raw", [
    ROWS,
    ROWS.replace("C25744", "C25744,"),                                   # surplus empty cell
    ROWS.replace(",", ", ").replace("R1, R2", "R1,R2"),
    ROWS + ",,,\n",                                                      # empty last row
    "Bill of materials\n\n" + ROWS,
    'Id;Designator;Footprint;Quantity;Designation;LCSC\n1;"R1,R2";0402;2;10k;C25744;;\n',
    "Name\tDesignator\tFootprint\tQuantity\tSupplier Part\n10k±1%\tR1,R2\t0402\t2\tC25744\n".encode("utf-16"),
    ROWS.encode("cp1252"),
    ROWS.replace("LCSC Part #", "JLCPCB Part #（optional）"),              # JLC's sample file
    ROWS.replace("LCSC Part #", "JLCPCB Part # (Optional)"),
    "Refs,Value,Footprint,Qty,DNP,LCSC\nR1-R2,10k,0402,2,,C25744\n",     # kicad-cli's defaults
])
def test_bom_dialects(analyze, raw):
    st = analyze(raw)
    line, = st.lines
    assert (line.part, line.refs, line.per_board, st.smt_joints) == ("C25744", ["R1", "R2"], 2, 4)


def test_reference_ranges(analyze):
    refs = "R1-R4 C09-C11 J1-2 U9-U7 SW1-R3"          # only the first two are ranges
    line, = analyze(f"part,designator\nX,{refs}\n").lines
    assert line.refs == ["R1", "R2", "R3", "R4", "C09", "C10", "C11", "J1-2", "U9-U7", "SW1-R3"]


@pytest.mark.parametrize("raw, message", [
    ("part,designator\nX,R1\nY,R2,R3\n", "line 3 has more cells than the header"),
    ("Component,Count\nX,1\n", "no header line"),
    (b"PK\x03\x04\0\0", "Export it as CSV"),
])
def test_unreadable_bom(analyze, raw, message):
    with pytest.raises(ValueError, match=message):
        analyze(raw)


def test_cpl_repeats_and_empty_rows(analyze):
    cpl = "Ref,Val,Package,PosX,PosY,Rot,Side\nR1,10k,R,1,1,0,bottom\nREF**,Logo,L,1,2,0,top\nREF**,Hole,H,5,5,0,top\n,,,,,,\n"
    assert analyze("part,designator,side\nX,R1,top\nY,R2,top\n", cpl=cpl).sides == 2
    with pytest.raises(ValueError, match="duplicate CPL designator R1"):
        analyze("part,designator\nX,R1\n", cpl=cpl.replace("REF**", "R1"))
    assert any("side is not read from the CPL" in w for w in analyze("part,qty\nX,1\n", cpl=cpl).warnings)


@pytest.mark.parametrize("text, mm", [("1e-05", 1e-5), ("-2.5E+1mm", -25), ("1.5in", 38.1), ("1000mil", 25.4), (".5", .5), ("", None)])
def test_cpl_coordinates(tmp_path, text, mm):
    f = tmp_path / "cpl.csv"
    f.write_text(f"Ref,PosX,PosY,Rot,Side\nR1,{text},0,0,top\n")
    assert read_cpl(f)["R1"].x == (mm if mm is None else pytest.approx(mm))


def test_altium_cpl(tmp_path):
    f = tmp_path / "cpl.csv"
    text = ('Altium Designer Pick and Place Locations\n\nUnits used: {0}\n\n'
            '"Designator","Comment","Layer","Footprint","Center-X({0})","Center-Y({0})","Rotation"\n'
            '"R1","10k","BottomLayer","R0402","{1}","{2}","90"\n')
    f.write_text(text.format("mm", "12.7", "2.54mm"))
    assert read_cpl(f) == {"R1": Placement("bottom", 12.7, 2.54, 90)}
    f.write_text(text.format("mil", "500", "100"))
    assert read_cpl(f)["R1"].x == pytest.approx(12.7) and read_cpl(f)["R1"].y == pytest.approx(2.54)
    f.write_text(text.format("mm", "12,7", "1"))
    with pytest.raises(ValueError, match="R1: can't read X position '12,7'"):
        read_cpl(f)

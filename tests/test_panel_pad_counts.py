"""Pad counts from X2 gerbers: which files and shapes count, and one board of a panel."""
import zipfile

import pytest

from gerber_text import gerber, rect, region
from jlcq.pads import count_pads


def test_pad_labels_in_combined_header(tmp_path):
    (tmp_path / "b.gtl").write_text("%FSLAX25Y25*MOIN*%\n%ADD10C,0.04*%\nD10*\n%TO.P,J1,1*%\nX100000Y0D03*\n"
                                    "%TO.P,J1,1*%\nX110000Y0D03*\n%TD*%\nM02*\n")
    assert count_pads(tmp_path) == {"J1": 2}          # 0.1 inch apart: two pads of one pin


def pinned(part, name, function="Copper,L1,Top"):
    """An X2 file with the pads of a part, (pin, x, y) each."""
    pads = "".join(f"%TO.P,{name},{pin}*%\nX{round(x * 1e6)}Y{round(y * 1e6)}D03*\n" for pin, x, y in part)
    return (f"%TF.FileFunction,{function}*%\n" if function else "") + gerber("D10*\n" + pads + "%TD*%\n", "R,1X1")


R1, CLIP = [("1", 0, 0), ("2", 2, 0)], [("1", 0, 0), ("1", 5, 0)]


@pytest.mark.parametrize("name, function, counts", [
    ("facemask/b.gtl", "Copper,L1,Top", {"R1": 2}), ("silkscreen-press.gtl", "Copper,L1,Top", {"R1": 2}),
    ("half_mask-F_Cu.gtl", "Copper,L1,Top", {"R1": 2}), ("facemask/b.gtl", "", {"R1": 2}),
    ("b.gts", "Soldermask,Top", {}), ("b-F_Mask.gbr", "", {})])
def test_pads_are_counted_on_copper_files(tmp_path, name, function, counts):
    with zipfile.ZipFile(tmp_path / "b.zip", "w") as z:
        z.writestr(name, pinned(R1, "R1", function=function))
    assert count_pads(tmp_path / "b.zip") == counts


def test_component_copper_that_is_no_pad(tmp_path):
    antenna = "%TO.C,ANT1*%\n" + region(rect(5, 5, 9, 9)) + "%TD*%\n"
    (tmp_path / "b.gtl").write_text(pinned(R1, "ANT1").replace("M02*", antenna + "M02*"))
    assert count_pads(tmp_path) == {"ANT1": 2}

"""Joint counts from package names."""
import pytest

from jlcq.parts import guess_joints


@pytest.mark.parametrize("package, joints, guessed", [
    ("0603x4", 8, False), ("0402x4", 8, False), ("0603", 2, False), ("0805x1.2mm", 2, False),
    ("HDR-1x4-2.54", 4, False),                 # C124378: componentPad 12 for 3 pieces [measured]
    ("HDR-2X5", 10, False), ("PinHeader_2x05_P2.54mm_Vertical", 10, False), ("Socket_10x12mm", 2, True),
    ("SOT-89", 3, False), ("SOT-89-5", 5, False), ("SOT-23-5", 5, False), ("SOT-323", 3, False),
    ("SC-59", 3, False), ("SOT-25", 5, False), ("SOT-26", 6, False), ("SOT-223-3", 4, False), ("SOT-223-6", 6, False),
    ("SOT223", 4, False), ("SOT353-1", 5, False), ("SOT-25_Handsoldering", 5, False), ("SC-88A", 5, False),
    ("LED0603", 2, False), ("LED_0603_1608Metric", 2, False), ("LED_WS2812B_PLCC4_5.0x5.0mm_P3.2mm", 2, True),
    ("TSSOP-16-1EP_4.4x5mm_P0.65mm", 17, False), ("SOP-8-EP", 9, False), ("QFN-32-1EP_5x5mm_P0.5mm", 33, False),
    ("LED_SMD:LED_0603_1608Metric", 2, False), ("Package_TO_SOT_SMD:SOT-23-5", 5, False),      # with KiCad's library name
    ("Connector_IDC:IDC-Header_2x08_P2.54mm_Vertical", 16, False), ("IDC-Header_2x08-1MP_P2.54mm_Latch_Vertical", 16, True),
])
def test_guess_joints_names(package, joints, guessed):
    assert guess_joints(package) == (joints, guessed)

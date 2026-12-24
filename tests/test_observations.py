"""The recorded JLC quotes in observations/, priced with the rates of their day."""
from pathlib import Path

from jlcq import calibrate as C, params as P


def test_every_recorded_price():
    """Every number JLC showed. One SMT line is known to the cent only, so it can be half a cent off."""
    obs = C.load_observations([Path(__file__).parent.parent / "observations"])
    rows = C.residuals(obs, P.plain(P.load()))
    assert len(rows) > 3400
    off = [(o.name, k, round(got - seen, 4)) for o, k, seen, got in rows if abs(seen - got) > 0.0049]
    assert off == [("skulpt-left panel 1x2 stan 10", "smt", 0.005)]

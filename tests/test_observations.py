"""The recorded JLC quotes in observations/, priced with the rates of their day."""
from pathlib import Path

from jlcq import calibrate as C, params as P


def test_every_recorded_price():
    """Bare boards to half a cent, assembly fees within four cents."""
    obs = C.load_observations([Path(__file__).parent.parent / "observations"])
    rows = C.residuals(obs, P.plain(P.load()))
    assert len(rows) > 3400
    off = [(o.name, k, round(got - seen, 2)) for o, k, seen, got in rows
           if abs(seen - got) > (0.0049 if o.kind == "pcb" else 0.0401)]
    assert not off

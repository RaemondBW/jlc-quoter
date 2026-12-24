"""What a report quotes: ordered quantities, options JLC lacks and saved warnings."""
import json
from pathlib import Path

import pytest

from jlcq import cli, params
from jlcq.jobs import _job_quotes
from jlcq.web import Workspace

DATA = Path(__file__).parent / "data"


@pytest.fixture
def ws(tmp_path):
    return Workspace(tmp_path, params.plain(params.load()))


def order(ws):
    return dict(pcb=dict(ws.schema["pcb"], layers=4, width_mm=80, height_mm=60, finish="enig", qty=10),
                pcba=dict(ws.schema["pcba"], **ws.schema["sample"], parts_cost=3.65), enabled=True)


def test_report_total_equals_quote(tmp_path, capsys):
    def run(*args):
        cli.main([str(a) for a in args])
        return capsys.readouterr().out
    board, bom = DATA / "plain2-gerbers.zip", tmp_path / "bom.csv"
    bom.write_text('part,designator,type,joints,unit_price\nC1,"R1,R2",basic,2,0.01\nC2,U1,extended,8,1.5\n')
    for qty in (3, 55, 60, 100):
        out = run("quote", board, "--bom", bom, "--offline", "-q", qty)
        report = json.loads(run("report", board, "--bom", bom, "-q", qty, "-o", tmp_path / "r.html"))
        assert f"ORDER TOTAL (excl. shipping/tax) {report['total']:.2f}" in out
        assert report["count"] == qty
        assert any("fixed quantities" in w for w in report["warnings"]) == (qty != 100)


def test_assembly_order_rounds_up_to_sold_quantity(ws):
    data = order(ws)
    data["pcb"].update(qty=60, panel="jlc", panel_x=2)
    q = ws.calculate(data)
    pcba = {**data["pcba"], "tier": q["tier"], "parts_cost": 3.65 * 120}
    _, pcb, aq, _ = _job_quotes(dict(pcb=dict(data["pcb"], qty=75, auto_confirm_file=False, flying_probe=True),
                                     pcba=dict(pcba, qty=120)), ws.root, ws.params, None, ws.db)
    assert q["total"] == round(pcb.total + aq.total, 2) and q["count"] == 120
    assert any("covers 150 for 120" in w for w in q["warnings"])
    assert ws.calculate(dict(data, enabled=False))["count"] == 120

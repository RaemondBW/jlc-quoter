"""Run the same Python dispatch used by Pyodide without a network connection."""
import base64
import json
from pathlib import Path
import runpy

import pytest

from jlcq import params
from jlcq.web import STATIC


@pytest.fixture
def browser(tmp_path, monkeypatch):
    rates = params.plain(params.load())
    monkeypatch.chdir(tmp_path)
    Path("rates.json").write_text(json.dumps(rates))
    call = runpy.run_path(str(STATIC / "browser_engine.py"))["call"]
    return lambda method, **data: json.loads(call(method, json.dumps(data)))


def files():
    board = Path(__file__).parent / "data/plain2-gerbers.zip"
    bom = b'LCSC Part #,Designator,unit_price,DNP\nc123,"R1,R2",0.5,\nC234,U1,,\nC999,D1,,yes\n'
    return dict(gerbers=base64.b64encode(board.read_bytes()).decode(),
                bom=base64.b64encode(bom).decode())


def test_shortage_reprices_assembly_and_respects_overrides(browser):
    assert browser("codes", bom=files()["bom"]) == ["C123", "C234"]
    catalog = dict(C123=dict(lcsc="C123", type="basic", jlc_price=25, jlc_stock=500,
                             jlc_detail=True, jlc_loss=2, jlc_least=12),
                   C234=dict(lcsc="C234", type="extended", std_only=True, xray=True,
                             jlc_ladder=[[1, 4], [10, 3]], jlc_stock=4, jlc_detail=True))
    q = browser("report", files=files(), catalog=catalog, lookupParts=True)
    assert q["assembly_tier"] == "standard" and q["parts"][0]["unit"] == .5
    assert q["out_of_stock"] == ["C234"] and not q["unknown_stock"]
    alt = q["available_assembly"]
    assert alt["assembly_tier"] == "economic" and alt["total"] < q["total"]
    assert alt["hand_solder"][0]["refs"] == ["U1"] and alt["hand_solder"][0]["quantity"] == 5
    assert any(l["key"] == "xray" for l in q["pcba"]["lines"])
    assert not any(l["key"] == "xray" for l in alt["pcba"]["lines"])
    more = browser("reprice", changes={"qty": 10})
    assert more["parts"][1]["unit"] == 3
    assert more["available_assembly"]["hand_solder"][0]["quantity"] == 10
    assert browser("reprice", changes={})["total"] == q["total"]


def test_no_stock_and_no_prices_are_distinct(browser):
    q = browser("report", files=files())
    assert q["missing_prices"] == ["C234"] and q["unknown_stock"] == ["C123", "C234"]
    assert not q["out_of_stock"]
    catalog = {c: dict(lcsc=c, jlc_stock=0, jlc_price=.5) for c in q["unknown_stock"]}
    alt = browser("report", files=files(), catalog=catalog)["available_assembly"]
    assert alt["pcba"] is None and len(alt["hand_solder"]) == 2
    q = browser("report", files=files(), assembly="standard", includeAlternatives=False)
    assert "available_assembly" not in q and q["assembly_tier"] == "standard"

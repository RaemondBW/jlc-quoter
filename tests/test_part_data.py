"""Parts that JLC's assembly library doesn't list."""
import json
import time
from base64 import b64encode
from pathlib import Path

import pytest

from jlcq import bom, cli, params
from jlcq.parts import PartDB
from jlcq.web import Workspace

BOARD = str(Path(__file__).parent / "data/plain2-gerbers.zip")


@pytest.fixture(scope="module")
def p():
    return params.plain(params.load())


@pytest.fixture
def analyze(tmp_path, p):
    """analyze(BOM text, boards, part data)"""
    def run(text, boards=5, db=None):
        f = tmp_path / "bom.csv"
        f.write_text(text)
        return bom.analyze(f, boards, p, db)
    return run


@pytest.fixture
def db(tmp_path):
    """db({code: fields}, **PartDB options) with a cache file"""
    def make(data, **kw):
        f = tmp_path / "parts.json"
        f.write_text(json.dumps({c: dict(dict(lcsc=c, fetched_at=time.time()), **r) for c, r in data.items()}))
        return PartDB(f, **kw)
    return make


@pytest.fixture
def run(capsys):
    def run(*args):
        cli.main([str(a) for a in args])
        return capsys.readouterr().out
    return run


@pytest.fixture
def ws(tmp_path, p):
    return Workspace(tmp_path, p)


def test_part_not_in_assembly_library(analyze, db):
    part = dict(type="extended", package="0402", jlc_detail=True, jlc_price=1, jlc_stock=3000)
    st = analyze("part,qty\nC7,1\n", db=db({"C7": dict(part, errors=["JLC library: not found (...)"])}, offline=True))
    assert not st.incomplete and not st.lines[0].in_library
    assert [w for w in st.warnings if "C7: not in JLC's assembly library" in w and "Check it on the order form" in w]
    st = analyze("part,qty\nC7,1\n", db=db({"C7": dict(part, errors=["JLC library: timed out"])}, offline=True))
    assert not st.incomplete and st.lines[0].in_library


def test_part_outside_jlc_library(run, tmp_path, monkeypatch):
    db = PartDB(tmp_path / "parts.json", offline=True)
    known = dict(type="extended", package="0603", jlc_price=1)
    db.data = {"C1": dict(known, lcsc="C1", errors=["JLC library: not found (not assemblable from JLC stock?)"]),
               "C2": dict(known, lcsc="C2", errors=["JLC library: timed out"])}
    monkeypatch.setattr(cli, "_db", lambda a: db)
    bom = tmp_path / "bom.csv"
    bom.write_text("part,qty\nC1,1\nC2,1\n")
    total, note = run("quote", BOARD, "--bom", bom, "-q", 5).splitlines()[-2:]
    assert "ORDER TOTAL" in total and "library according to jlcsearch: C1. JLC may refuse" in note
    table = run("quote", BOARD, "--bom", bom, "-q", "5,10").splitlines()
    assert "incomplete" not in table[1]


def test_report_names_parts_outside_jlc_library(ws):
    from jlcq.reports import analyze
    ws.db.data = {"C1": dict(lcsc="C1", jlc_price=1, errors=["JLC library: not found (not assemblable from JLC stock?)"]),
                  "C2": dict(lcsc="C2", jlc_price=1, errors=["JLC library: timed out"])}
    board = Path(__file__).parent / "data/plain2-gerbers.zip"
    q = analyze(ws, dict(files={"gerbers": b64encode(board.read_bytes()), "bom": b64encode(b"part,qty\nC1,1\nC2,1\n")}))
    assert q["not_in_library"] == ["C1"]

"""One active design in the browser worker's in-memory filesystem."""
import base64
import copy
import csv
import io
import json
import re
import tempfile
from pathlib import Path

from jlcq.bom import LCSC_COLS, _group_rows
from jlcq.web import Workspace
from jlcq.reports import analyze, reprice

params = json.loads(Path("rates.json").read_text())
workspace = None


def rows(raw):
    reader = csv.DictReader(io.StringIO(raw.decode("utf-8-sig"), newline=""))
    return [{(k or "").strip().lower(): (v or "").strip() for k, v in row.items()} for row in reader]


def codes(bom):
    return sorted({code for code, *_ in _group_rows(rows(base64.b64decode(bom, validate=True)))
                   if re.fullmatch(r"C[0-9]{1,12}", code)})


def stock(ws, q):
    short, unknown = [], []
    for part in q["parts"]:
        code = part["part"]
        available = ws.db.data.get(code, {}).get("jlc_stock")
        part["stock"] = available
        if part["price_from"] == "jlc" and ws.db.data.get(code, {}).get("source") == "JLCSearch":
            part["price_from"] = "JLCSearch"
        if available is None:
            unknown.append(code)
        elif available < part["buy"]:
            short.append(code)
    return short, unknown


def available_quote(ws, q, short, unknown):
    # Removing a Standard-only component can change the tier, spares and MOQ.
    # Recheck purchases after each change, including the all-unavailable case.
    alt = copy.copy(ws)
    alt.files = dict(ws.files, bom="available.csv")
    data = dict(pcb=q["settings"], pcba=q["assembly"], enabled=True)
    result = q
    omit = set()
    while short:
        omit.update(short)
        if all(line["part"] in omit for line in q["parts"]):
            data["enabled"] = False
        else:
            source = rows((ws.root / ws.files["bom"]).read_bytes())
            with (ws.root / alt.files["bom"]).open("w", newline="") as f:
                writer = csv.DictWriter(f, fieldnames=list(dict.fromkeys([*source[0], "dnp"])))
                writer.writeheader()
                for row in source:
                    code = next((row[k] for k in LCSC_COLS if row.get(k)), "")
                    # Preserve row numbering for parts without an identifier.
                    if code.upper() in omit:
                        row["dnp"] = "1"
                    writer.writerow(row)
        alt.cache = {k: v for k, v in alt.cache.items() if k == "geometry" or k[0] == "pads"}
        result = alt.calculate(data)
        short, unknown = stock(ws, result)
    hand = [dict(part=p["part"], refs=p["refs"], quantity=p["per_board"] * q["count"],
                 stock=p["stock"], required=p["buy"]) for p in q["parts"] if p["part"] in omit]
    return dict(total=result["total"], assembly_tier=result["tier"], incomplete=result["incomplete"],
                unknown_stock=unknown, hand_solder=hand, pcb=result["pcb"], pcba=result["pcba"],
                warnings=result["warnings"], parts=result["parts"])


def enrich(ws, q):
    short, unknown = stock(ws, q)
    q.update(quantity=q["count"], per_board=round(q["total"] / q["count"], 2),
             currency="USD", assembly_tier=q["tier"], out_of_stock=short, unknown_stock=unknown,
             catalog=ws.db.data, lookupParts=ws.lookup, includeAlternatives=ws.alternates)
    if ws.lookup and any(not ws.db.data.get(p["part"], {}).get("jlc_detail") for p in q["parts"]):
        q["warnings"].append("Some supplier details are missing. Price breaks, spares, assembly restrictions and X-ray fees may be estimated.")
    if unknown:
        q["warnings"].append("Stock unverified for " + ", ".join(unknown))
    if ws.alternates:
        q["available_assembly"] = available_quote(ws, q, short, unknown)
    return q


def call(method, payload):
    global workspace
    data = json.loads(payload)
    if method == "codes":
        return json.dumps(codes(data["bom"]))
    if method == "reprice":
        return json.dumps(enrich(workspace, reprice(workspace, data["changes"])))
    if method != "report":
        raise ValueError("Unsupported request")
    temp = tempfile.TemporaryDirectory()
    try:
        ws = Workspace(Path(temp.name), params)
        ws.temp = temp
        ws.lookup = data.get("lookupParts", False)
        ws.alternates = data.get("includeAlternatives", True)
        ws.db.data = {code: dict(record, lcsc=code) for code, record in data.get("catalog", {}).items()
                      if re.fullmatch(r"C[0-9]{1,12}", code)}
        result = json.dumps(enrich(ws, analyze(ws, data)), allow_nan=False)
    except Exception:
        temp.cleanup()
        raise
    if workspace:
        workspace.temp.cleanup()
    workspace = ws
    return result

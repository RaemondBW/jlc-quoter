"""Offline demo built from waffle87/Sweep production files by refresh_demo.py."""
import csv
import json
import tempfile
from datetime import datetime, timezone, timedelta
from pathlib import Path

from .parts import PartDB

ROOT = Path(__file__).with_name("sweep")


def populate(ws):
    board = json.loads((ROOT / "board.json").read_text())
    snapshot = json.loads((ROOT / "catalog.json").read_text())
    checked = datetime.fromisoformat(snapshot["checked"])
    ws.root = Path(tempfile.mkdtemp(dir=ws.root))
    ws.db = PartDB(path=ws.root / "unused.json", offline=True)
    ws.db.data = snapshot["parts"]
    # Only LCSC ladders are supplied. Never substitute JLC's unit price.
    for part in ws.db.data.values():
        part["stock_checked_at"] = snapshot["checked"]
        if datetime.now(timezone.utc) - checked >= timedelta(hours=72):
            part["jlc_stock"] = None
    ws.files = {"bom": "bom.csv", "cpl": "positions.csv"}
    (ws.root / "positions.csv").write_bytes((ROOT / "positions.csv").read_bytes())
    with (ROOT / "bom.csv").open(newline="") as src, (ws.root / "bom.csv").open("w", newline="") as dst:
        reader = csv.DictReader(src)
        writer = csv.DictWriter(dst, fieldnames=[*reader.fieldnames, "moq"])
        writer.writeheader()
        for row in reader:
            record = ws.db.data[row["LCSC Part #"]]
            if row["Value"] != record["mfr"]:
                record["description"] = f'{row["Value"]} · {record["mfr"]}'
            writer.writerow(dict(row, moq=record["moq"]))
    ws.artwork = board["artwork"]
    # Use the Gerber pad counts without parsing the copper layers in WebAssembly.
    ws.cache = {("pads", None, None): board["pads"]}
    board["pcb"]["designs"] = 2
    board["sources"]["designs"] = "Sweep ordering guide"
    board["warnings"] = [
        "Each panel contains a left and right half. The production BOM excludes key switches, displays and case hardware.",
        "Lead-free HASL assumed. Two 5 mm assembly rails included, as in the recorded Sweep order.",
        "LCSC catalog pricing is separate from JLC assembly inventory. Confirm availability before ordering.",
    ]
    return board, dict(date=checked.date().isoformat(), lcsc_stock={
        code: part["stock"] for code, part in ws.db.data.items()
    })

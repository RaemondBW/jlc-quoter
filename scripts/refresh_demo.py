"""Rebuild the public Sweep fixture from its pinned Gerbers and fresh catalog data."""
import base64
import csv
import io
import json
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from urllib.request import urlopen

from jlcq import params
from jlcq.pads import count_pads
from jlcq.parts import JLC_DETAIL_URL, JLC_URL, LCSC_URL, PAUSE_S, _get_json
from jlcq.web import Workspace

REV = "62c8d073c93947a84e81b1c8b9742dee068c6c29"
BASE = f"https://raw.githubusercontent.com/waffle87/sweep/{REV}/"
DEST = Path(__file__).resolve().parents[1] / "src/jlcq/sweep"


def supplier(code, get):
    product = get("lcsc", LCSC_URL, code)["result"]
    detail = get("jlc", JLC_DETAIL_URL, code)["data"]
    hits = get("mirror", JLC_URL, code)["components"]
    if product["productCode"] != code or detail["componentCode"] != code:
        raise ValueError(f"Unexpected supplier response for {code}")
    preferred = any(str(hit["lcsc"]) == code[1:] and hit.get("is_preferred") for hit in hits)
    ladder = sorted([int(row["ladder"]), float(row["usdPrice"])] for row in product["productPriceList"])
    if not ladder or any(n <= 0 or price <= 0 for n, price in ladder):
        raise ValueError(f"Missing USD prices for {code}")
    return dict(lcsc=code, mfr=product["productModel"], package=product["encapStandard"],
                description=product["productModel"], ladder=ladder, moq=int(product["minBuyNumber"]),
                stock=product["stockNumber"], jlc_stock=detail["stockCount"],
                type="preferred" if preferred else "basic" if detail["componentLibraryType"] == "base" else "extended",
                jlc_detail=True, jlc_loss=detail["lossNumber"], jlc_least=detail["leastNumber"],
                std_only=detail["componentProductType"] == 2, xray=detail["xrayFlag"],
                tht=detail["assemblyProcess"] == "THT")


def refresh(read, get):
    files = {key: read(name) for key, name in
             dict(gerbers="gerbers.zip", bom="bom.csv", cpl="positions.csv").items()}
    rows = list(csv.DictReader(io.StringIO(files["bom"].decode("utf-8-sig"))))
    with tempfile.TemporaryDirectory() as temp:
        ws = Workspace(Path(temp), params.plain(params.load()))
        imported = ws.upload({k: base64.b64encode(v) for k, v in files.items()})
        pads = count_pads(ws.root / ws.files["gerbers"])
    refs = [ref.strip() for row in rows for ref in row["Designator"].split(",")]
    positions = list(csv.DictReader(io.StringIO(files["cpl"].decode("utf-8-sig"))))
    if sorted(refs) != sorted(p["Designator"] for p in positions) or not set(refs) <= pads.keys():
        raise ValueError("BOM, placement and Gerber pad references disagree")
    catalog = {r["LCSC Part #"]: supplier(r["LCSC Part #"], get) for r in rows}
    snapshot = dict(checked=datetime.now(timezone.utc).isoformat(timespec="seconds"), parts=catalog)
    DEST.mkdir(exist_ok=True)
    (DEST / "catalog.json").write_text(json.dumps(snapshot, indent=2, allow_nan=False) + "\n")
    (DEST / "board.json").write_text(json.dumps(dict(imported, pads=pads, artwork=ws.artwork),
                                                 separators=(",", ":"), allow_nan=False) + "\n")
    for key, name in [("bom", "bom.csv"), ("cpl", "positions.csv")]:
        (DEST / name).write_bytes(files[key])


if __name__ == "__main__":
    def get(source, url, code):
        time.sleep(PAUSE_S)
        return _get_json(url.format(code=code))

    def read(name):
        with urlopen(BASE + "production/" + name, timeout=30) as response:
            return response.read()

    refresh(read, get)

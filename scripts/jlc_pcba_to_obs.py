"""Convert raw assembly captures (smt-order price API, see README) into observation TOML.

    uv run python scripts/jlc_pcba_to_obs.py observations/raw/jlc-pcba-*.json observations/pcba-api-2026-12-08.toml

Each raw row: {tag, n, r: {...flat numbers, echo, pcbm}, sp: smtPriceInfo, money: {pcb, smt}}.
The test BOMs are fixed (probe-boards/pcba): r100 = 100x C25804 0603 (top), mix = r100 + RP2040
(extended) + NE555DR (preferred) + 4-pin THT header (+ 10x 0402 C1525 on the bottom for the
double-sided "ds" project). The 50x50 board was lead-free HASL with the flying-probe test on.
"""

import json
import re
import sys
from pathlib import Path

# code -> (per board, joints, mount, kind)
R100 = {"C25804": (100, 2, "smt", "basic")}
MIX = {**R100, "C2040": (1, 57, "smt", "extended"), "C7593": (1, 8, "smt", "preferred"),
       "C124378": (1, 4, "tht", "extended")}
DS = {**MIX, "C1525": (10, 2, "smt", "basic")}

PCB_KEYS = {"projectMoney": "engineering", "stencilMoney": "board", "specialMoney": "board",
            "adornPutMoney": "opt.finish", "testsMoney": "etest", "fillMoney": "film",
            "bigBoardMoney": "big_board"}
RAILS = {"0": "none", "2": "both", "3": "x", "4": "y"}   # needTechnics: 3 = on the width sides, 4 = length


def toml_val(v):
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return json.dumps(v)
    return repr(round(v, 4)) if isinstance(v, float) else str(v)


def row_to_quote(x):
    tag, n, r, sp = x["tag"], x["n"], x["r"], x.get("sp") or {}
    if tag in ("lf-t0", "lf-t1"):          # test-off runs priced a different build time; skip
        return None
    bom = DS if tag.startswith("ds-") else MIX if tag.startswith("mix-") else R100
    tier = "standard" if "std" in tag else "economic"
    pcb = {"size": "50x50", "qty": n, "finish": "hasl_lead_free"}
    boards = n
    echo = (r.get("echo") or "").split("/")
    if tag.startswith(("p", "std-p")) and len(echo) >= 7:          # JLC panel
        # JLC's "X" count runs along the length (echo[4]) and "Y" along the width (echo[3]).
        X, Y = int(echo[1]), int(echo[2])
        pcb.update(panel="jlc", panel_x=Y, panel_y=X, rails=RAILS[echo[6]], panel_spacing_mm=2)  # API: rowSpacing 2
        boards = n * X * Y
    elif tag.startswith(("cust", "std-cust")):
        pcb.update(panel="customer", panel_x=2, panel_y=2)
        boards = n * 4
    elif tag.startswith("s") and "x" in tag and len(echo) >= 3:   # single board, custom size
        pcb["size"] = f"{echo[3]}x{echo[4]}"
    if tag in ("lead", "lead-t2", "enig"):                          # PCB-only checks, 100x100
        pcb.update(size="100x100", finish={"enig": "enig"}.get(tag, "hasl_leaded"))
    pcba = {"tier": tier, "qty": boards, "sides": 2 if tag.startswith("ds-") else 1}

    placed = {code: per * boards for code, (per, _, _, _) in bom.items()}
    bought = {c["componentCode"]: c["calcQuantity"] for c in sp.get("componentList") or []}
    extra = sum((bought.get(code, placed[code]) - placed[code]) * j
                for code, (per, j, mount, _) in bom.items() if mount == "smt")
    pcba.update(
        smt_joints=sum(per * j for per, j, mount, _ in bom.values() if mount == "smt"),
        tht_joints=sum(per * j for per, j, mount, _ in bom.values() if mount == "tht"),
        unique_basic=sum(1 for _, _, mt, k in bom.values() if mt == "smt" and k == "basic"),
        unique_extended=sum(1 for _, _, mt, k in bom.values() if mt == "smt" and k == "extended"),
        unique_preferred=sum(1 for _, _, mt, k in bom.values() if mt == "smt" and k == "preferred"),
        parts_cost=sp.get("materialMoney") or r.get("materialMoney") or 0.0,
        nitrogen="Nitrogen" in (r.get("personal") or ""),
    )
    if extra:
        pcba["extra_smt_joints"] = extra
    extra_tht = sum((bought.get(code, placed[code]) - placed[code]) * j
                    for code, (per, j, mount, _) in bom.items() if mount == "tht")
    if extra_tht:
        pcba["extra_tht_joints"] = extra_tht

    obs = {}
    for src, key in (("smtProjectMoney", "setup"), ("smtSteelMoney", "stencil"), ("padPatchMoney", "smt"),
                     ("speciesMoney", "feeder"), ("manualWeldProjectMoney", "hand_labor"),
                     ("manualWeldMoney", "manual"), ("packageMoney", "packing"),
                     ("fixtureMoney", "fixtures"), ("smtBigBoardMoney", "large_size"),
                     ("materialMoney", "parts")):
        v = sp.get(src, r.get(src))
        if v:
            obs[key] = v
    m = re.search(r"Nitrogen reflow soldering=([\d.]+)", r.get("personal") or "")
    if m:
        obs["nitrogen"] = float(m.group(1))
    obs["total"] = x["money"]["smt"]
    if x["money"].get("pcb") is not None:
        obs["pcb.total"] = round(x["money"]["pcb"], 2)
    for kv in (r.get("pcbm") or "").split(","):
        if "=" in kv:
            k, v = kv.split("=")
            if k in PCB_KEYS:
                obs[f"pcb.{PCB_KEYS[k]}"] = round(float(v), 2)
    if tag in ("lead", "lead-t2", "enig"):
        obs = {k: v for k, v in obs.items() if k.startswith("pcb.")}
    name = f"{tag} {tier[:4]} {n}{' panels' if pcb.get('panel') else ''}"
    return name, pcb, pcba, obs


def main(args):
    *srcs, out = args
    seen, quotes = set(), []
    for s in srcs:
        for x in json.loads(Path(s).read_text()):
            q = row_to_quote(x)
            if not q or q[0] in seen:
                continue
            seen.add(q[0])
            quotes.append(q)
    lines = ["# Assembly quotes from the smt-order page's price API (logged in, web price, USD), 2026-12-08.",
             "# Generated by scripts/jlc_pcba_to_obs.py from observations/raw/jlc-pcba-*.json.", ""]
    for name, pcb, pcba, obs in quotes:
        lines += ["[[quote]]", f"name = {json.dumps(name)}", 'date = "2026-12-08"', 'kind = "pcba"',
                  "[quote.spec.pcb]"] + [f"{k} = {toml_val(v)}" for k, v in pcb.items()]
        lines += ["[quote.spec.pcba]"] + [f"{k} = {toml_val(v)}" for k, v in pcba.items()]
        lines += ["[quote.observed]"] + [f"{json.dumps(k) if '.' in k else k} = {toml_val(v)}" for k, v in obs.items()]
        lines.append("")
    Path(out).write_text("\n".join(lines))
    print(f"{len(quotes)} quotes -> {out}")


if __name__ == "__main__":
    main(sys.argv[1:])

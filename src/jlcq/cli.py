"""jlcq command line."""

from __future__ import annotations

import argparse
import math
import sys
import tomllib
import zipfile
from pathlib import Path

from . import bom as B
from . import calibrate as C
from . import params as P
from . import probe
from .parts import PartDB
from .model import economic_eligible, PcbaSpec, PcbSpec, Quote, pcba_defaults_from_pcb, quote_pcb, quote_pcba


def _parse_val(v: str):
    lv = v.lower()
    if lv in ("true", "yes", "on"):
        return True
    if lv in ("false", "no", "off"):
        return False
    try:
        return int(v)
    except ValueError:
        pass
    try:
        return float(v)
    except ValueError:
        return v


def _sets(pairs: list[str] | None) -> dict:
    out = {}
    for s in pairs or []:
        k, _, v = s.partition("=")
        out[k.strip()] = _parse_val(v.strip())
    return out


def _qtys(s: str | None) -> list[int] | None:
    return [int(x) for x in s.split(",")] if s else None


def print_quote(title: str, q: Quote, per: int | None = None, unit: str = "board") -> None:
    print(f"== {title}")
    for l in q.lines:
        note = f"  ({l.note})" if l.note else ""
        print(f"  {l.label:<34} {l.amount:>10.2f}  [{l.key}]{note}")
    each = f"   ${q.total / per:.4f}/{unit}" if per else ""
    print(f"  {'TOTAL':<34} {q.total:>10.2f}{each}")
    for w in q.warnings:
        print(f"  ! {w}")


# ---------------------------------------------------------------------------

def cmd_pcb(a, p) -> None:
    base = _sets(a.set)
    qtys = _qtys(a.qty) or [base.get("qty", 5)]
    if len(qtys) == 1:
        spec = PcbSpec.from_dict({**base, "qty": qtys[0]})
        print_quote(_pcb_title(spec), quote_pcb(spec, p), spec.qty * spec.boards_per_panel)
        return
    print(f"{'qty':>6} {'total':>10} {'per board':>10}")
    for q in qtys:
        quote = quote_pcb(PcbSpec.from_dict({**base, "qty": q}), p)
        print(f"{q:>6} {quote.total:>10.2f} {quote.total / q:>10.4f}")


def _pcb_title(s: PcbSpec) -> str:
    if s.panel == "customer" and s.boards_per_panel == 1:
        return f"PCB {s.layers}L {s.qty} customer panels ({s.unit_w_mm:g}x{s.unit_h_mm:g}mm)"
    if s.panel == "none":
        return f"PCB {s.layers}L {s.width_mm:g}x{s.height_mm:g}mm x{s.qty}"
    return (f"PCB {s.layers}L {s.qty} panels of {s.panel_x}x{s.panel_y} "
            f"({s.unit_w_mm:g}x{s.unit_h_mm:g}mm, {s.qty * s.boards_per_panel} boards)")


def _min_pcb_qty(n: int, p: dict) -> int:
    """Smallest PCB qty JLC offers that covers n boards."""
    return next((q for q in p["pcb"]["allowed_qty"] if q >= n), n)


def _pads(design=None, gerbers=None) -> dict[str, int]:
    from .pads import count_pads
    pads = count_pads(gerbers) if gerbers else {}
    if design:
        pads.update(count_pads(design))
    return pads


def _detect_files(paths: list[Path]):
    from .detect import detect
    missing = [str(f) for f in paths if not f.exists()]
    if missing:
        raise ValueError(f"not found: {', '.join(missing)}")
    return detect(paths)


def _detected_pcb(pcb_d: dict, a_d: dict, job_dir: Path, cache) -> tuple[dict, list[str]]:
    """Fill [pcb] keys the job doesn't set from pcb.design / pcb.gerbers (or the pcba ones).
    Keys set in the job win."""
    from .detect import pcb_fields
    srcs = []
    use_assembly = pcb_d.pop("detect", True)
    for key in ("design", "gerbers"):
        value = pcb_d.pop(key, None)
        if not value and use_assembly:
            value = a_d.get(key)
        if value:
            srcs.extend([value] if isinstance(value, str) else value)
    if not srcs:
        return pcb_d, []
    paths = tuple(job_dir / s for s in srcs)
    if paths not in cache:
        cache[paths] = _detect_files(paths)
    rep = cache[paths]
    found = pcb_fields(rep)
    if "size" not in found and "size" not in pcb_d and not {"width_mm", "height_mm"} <= pcb_d.keys():
        raise ValueError("No board dimensions detected. Set pcb.size or include the outline.")
    if a_d.get("bom") and any(f.key == "finish" and f.source == "default" for f in rep.findings):
        found["finish"] = "hasl_lead_free"
    filled = {k: v for k, v in found.items() if k not in pcb_d}
    if "min_hole_mm" in pcb_d:
        filled.pop("min_via", None)
    if "size" in filled and ("width_mm" in pcb_d or "height_mm" in pcb_d):
        w, h = filled.pop("size").split("x")
        for k, v in (("width_mm", w), ("height_mm", h)):
            if k not in pcb_d:
                filled[k] = float(v)
    notes = [f"detected from {', '.join(srcs)}: " + ", ".join(f"{k}={v}" for k, v in filled.items())]
    defaults = [f.key for f in rep.findings if f.source == "default" and f.key in filled]
    if defaults:
        notes.append("Assumed defaults (absent from files): " + ", ".join(defaults))
    if "min_via" in filled and float(filled["min_via"]) < .3:
        notes.append("Pricing the detected via tier. A quote left at the form default may omit this surcharge.")
    notes += rep.warnings
    return {**filled, **pcb_d}, notes


def _job_quotes(job: dict, job_dir: Path, p: dict, qty: int | None, db: PartDB | None = None, *, cache=None):
    # Cache only for one invocation, so edited production files take effect on the next quote.
    if cache is None:
        cache = {}
    if qty is not None and qty <= 0:
        raise ValueError("quantity must be positive")
    pcb_d = dict(job.get("pcb", {}))
    a_d = dict(job.get("pcba", {}))
    design = a_d.get("design") or pcb_d.get("design")
    gerbers = a_d.get("gerbers") or pcb_d.get("gerbers")
    panel_auto = not ("panel_x" in pcb_d or "panel_y" in pcb_d)
    pcb_d, detect_notes = _detected_pcb(pcb_d, a_d, job_dir, cache)
    if a_d.get("bom") and panel_auto and pcb_d.get("panel") == "customer" and pcb_d.get("panel_x", 1) > 1:
        detect_notes.append("Assuming the BOM and CPL cover the full customer panel. Quantity counts panels. "
                            "For a single-board BOM set pcb.panel_x and pcb.panel_y.")
        pcb_d.update(panel_x=1, panel_y=1)
    if a_d:
        pcb_d.setdefault("flying_probe", True)    # the assembly flow orders the board e-tested
        pcb_d.setdefault("auto_confirm_file", False)
    if a_d.pop("edge_rails", False):
        # Standard assembly: JLC adds two 5 mm rails along the long edges of a single board when
        # parts sit near the edge ("board size would be modified ... adding two 5mm edge rails")
        base = PcbSpec.from_dict(pcb_d)
        w, h = base.width_mm, base.height_mm
        pcb_d["size"] = f"{w}x{h + 10}" if h <= w else f"{w + 10}x{h}"
    per_panel = PcbSpec.from_dict({**pcb_d, "qty": 1}).boards_per_panel
    if per_panel < 1 or pcb_d.get("qty", 1) <= 0 or a_d.get("qty", 1) <= 0:
        raise ValueError("order and panel quantities must be positive")
    if a_d.get("tier", "economic") not in ("auto", "economic", "standard"):
        raise ValueError("assembly tier must be auto, economic or standard")
    if qty is None and a_d.get("qty") and "qty" not in pcb_d:
        pcb_d["qty"] = _min_pcb_qty(math.ceil(a_d["qty"] / per_panel), p)
    if qty is not None:   # qty = boards; the PCB order is in panels when panelized
        pcb_d["qty"] = _min_pcb_qty(math.ceil(qty / per_panel), p) if a_d else qty
        if a_d:
            a_d["qty"] = qty
    pcb = PcbSpec.from_dict(pcb_d)
    pq = quote_pcb(pcb, p)
    pq.warnings[:0] = detect_notes
    aq = None
    stats = None
    if a_d:
        bom_path = a_d.pop("bom", None)
        cpl_path = a_d.pop("cpl", None)
        joints_override = a_d.pop("joints", None)      # [pcba.joints] C356849 = 43
        a_d.pop("gerbers", None)
        a_d.pop("design", None)
        a_d.setdefault("qty", pcb.qty * pcb.boards_per_panel)
        if a_d["qty"] > pcb.qty * pcb.boards_per_panel:
            raise ValueError("Assembly quantity exceeds the number of boards ordered")
        a_d = pcba_defaults_from_pcb(a_d, pcb)
        if not bom_path and a_d.get("tier") == "auto":
            raise ValueError("automatic assembly tier requires a BOM")
        if bom_path:
            def source(value):
                if isinstance(value, list):
                    value = next((v for v in value if not v.endswith(".gbrjob")), None)
                return job_dir / value if value else None

            gerber_path = source(gerbers)
            pad_key = ("pads", source(design), gerber_path)
            if pad_key not in cache:
                cache[pad_key] = _pads(source(design), gerber_path)
            pads = cache[pad_key]

            def analyze(tier):
                return B.analyze(job_dir / bom_path, a_d["qty"], p, db,
                                 job_dir / cpl_path if cpl_path else None, tier,
                                 joints_override, pads, gerber_path, geometry_cache=cache.setdefault("geometry", {}))

            auto = a_d.get("tier", "auto") == "auto"
            if auto:
                eco = p["pcba"]["economic"]
                standard = (pcb.panel == "jlc" or pcb.finish not in eco["finishes"]
                            or a_d["qty"] > eco["max_qty"] or a_d.get("flex"))
                a_d["tier"] = "standard" if standard else "economic"
            stats = analyze(a_d["tier"])
            if auto and a_d["tier"] == "economic" and (stats.standard_only or stats.sides not in eco["sides"]):
                a_d["tier"] = "standard"
                stats = analyze("standard")
            if auto:
                pq.warnings.append(f"Assumed {a_d['tier']} assembly. Set pcba.tier to override.")
            for k in ("smt_joints", "extra_smt_joints", "tht_joints", "extra_tht_joints", "unique_basic", "unique_extended",
                      "unique_preferred", "parts_cost", "xray_components", "sides", "stencil_sides"):
                a_d.setdefault(k, getattr(stats, k))
        spec = PcbaSpec.from_dict(a_d)
        aq = quote_pcba(spec, p)
        if a_d.get("tier", "economic") == "economic" and pcb.panel == "jlc":
            aq.warnings.append("JLC doesn't offer Economic assembly on a 'Panel by JLCPCB' (V-cut) panel; "
                               "the quote page forces Standard (set pcba.tier=standard)")
        gap = p["pcba"]["standard"].get("spread_warn_below")
        if spec.tier == "standard" and gap and economic_eligible(spec, p)[0]:
            # [measured once] JLC added a "Handing fee" (API: spreadFee) of $12.58 to a Standard order
            # whose Standard price was only $2.46 above what Economic would cost; rule not known yet
            econ = dict(a_d, tier="economic", extra_smt_joints=0, extra_tht_joints=0)
            econ_total = quote_pcba(PcbaSpec.from_dict(econ), p).total
            if aq.total - econ_total < gap:
                aq.warnings.append(f"Standard (${aq.total:.2f}) is close to Economic (~${econ_total:.2f}) for this "
                                   f"job; JLC may add a 'Handing fee' (seen: $12.58 when the gap was $2.46), "
                                   f"not included here")
        ok_fin = p["pcba"]["economic"].get("finishes")
        if a_d.get("tier", "economic") == "economic" and ok_fin and pcb.finish not in ok_fin:
            aq.warnings.append(f"JLC only offers Economic assembly with {' or '.join(ok_fin)} "
                               f"(board is {pcb.finish}); set pcb.finish or use tier=standard")
    return pcb, pq, aq, stats


def _db(a) -> PartDB:
    return PartDB(offline=getattr(a, "offline", False), refresh=getattr(a, "refresh", False))


def print_bom(st: B.BomStats) -> None:
    print(f"  {'part':<10} {'type':<9} {'mnt':<3} {'/bd':>4} {'jts':>4} {'buy':>6} {'unit $':>9} {'cost $':>9} src  joints via  description")
    for l in st.lines:
        print(f"  {l.part[:10]:<10} {l.type:<9} {l.mount:<3} {l.per_board:>4} {l.joints:>4} {l.buy:>6} "
              f"{l.unit:>9.4f} {l.cost:>9.2f} {l.price_from:<4} {l.joints_from:<11} {l.desc[:40]}")
    for w in st.warnings:
        print(f"  ! {w}")


def cmd_quote(a, p) -> None:
    db = _db(a)
    path = Path(a.job)
    if path.suffix.lower() == ".toml":
        if a.bom or a.cpl:
            raise ValueError("Set bom and cpl in the job or supply a Gerber zip/folder directly")
        job = tomllib.loads(path.read_text())
    else:
        key = "design" if path.suffix == ".kicad_pcb" else "gerbers"
        job = {"pcb": {key: str(path.resolve())}}
        if a.cpl and not a.bom:
            raise ValueError("--cpl requires --bom")
        if a.bom:
            job["pcba"] = {"bom": str(Path(a.bom).resolve())}
            if a.cpl:
                job["pcba"]["cpl"] = str(Path(a.cpl).resolve())
        path = path.resolve()
    over = _sets(a.set)
    for k, v in over.items():
        sect, _, key = k.partition(".")
        if sect not in ("pcb", "pcba") or not key:
            raise ValueError(f"expected pcb.FIELD or pcba.FIELD, got {k}")
        job.setdefault(sect, {})[key] = v
    qtys = _qtys(a.qty)
    if not qtys or len(qtys) == 1:
        pcb, pq, aq, stats = _job_quotes(job, path.parent, p, qtys[0] if qtys else None, db)
        db.save()
        unit = "panel" if pcb.panel == "customer" and pcb.boards_per_panel == 1 else "board"
        print_quote(_pcb_title(pcb), pq, pcb.qty * pcb.boards_per_panel, unit)
        total = pq.total
        if aq:
            n = job["pcba"].get("qty", pcb.qty * pcb.boards_per_panel) if not qtys else qtys[0]
            if stats:
                print()
                print_bom(stats)
                print(f"\n  BOM: {stats.smt_joints} SMT + {stats.tht_joints} THT joints/{unit}, "
                      f"{stats.unique_basic} basic / {stats.unique_extended} extended / "
                      f"{stats.unique_preferred} preferred unique, {stats.sides} side(s)")
            print()
            tier = stats.tier if stats else job["pcba"].get("tier", "economic")
            print_quote(f"Assembly ({tier}) x{n}", aq, n, unit)
            total += aq.total
            label = "PARTIAL TOTAL, UNPRICED PARTS" if stats and stats.incomplete else "ORDER TOTAL"
            print(f"\n== {label} (excl. shipping/tax) {total:.2f}   ${total / n:.4f}/{unit}")
        return
    print(f"{'qty':>6} {'pcb':>10} {'assembly':>10} {'(parts)':>10} {'total':>10} {'per unit':>10}  tier / unit")
    cache = {}
    for q in qtys:
        try:
            pcb, pq, aq, stats = _job_quotes(job, path.parent, p, q, db, cache=cache)
        except ValueError as e:
            print(f"{q:>6}  n/a: {e}")
            continue
        if stats and stats.incomplete:
            print(f"{q:>6}  incomplete: missing component prices")
            continue
        at = aq.total if aq else 0.0
        parts = aq.items().get("parts", 0.0) if aq else 0.0
        divisor = q if aq else q * pcb.boards_per_panel
        tier = stats.tier if stats else job.get("pcba", {}).get("tier", "economic" if aq else "-")
        unit = "panel" if pcb.panel == "customer" and pcb.boards_per_panel == 1 else "board"
        print(f"{q:>6} {pq.total:>10.2f} {at:>10.2f} {parts:>10.2f} {pq.total + at:>10.2f} "
              f"{(pq.total + at) / divisor:>10.4f}  {tier} / {unit}")
    db.save()


def _toml_val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, (int, float)):
        return f"{v:g}" if isinstance(v, float) else str(v)
    return f'"{v}"'


def cmd_detect(a, p) -> None:
    from .detect import pcb_fields
    rep = _detect_files([Path(f) for f in a.files])
    print(f"{'option':<22} {'value':<16} {'from':<9} based on")
    for f in sorted(rep.findings, key=lambda f: (f.source == "default", f.key)):
        print(f"{f.key:<22} {str(f.value):<16} {f.source:<9} {f.note}")
    for w in rep.warnings:
        print(f"  ! {w}")
    if rep.choices:
        print("\nNot in the files (JLC defaults; set them in the job if you want them):")
        for c in rep.choices:
            print(f"  - {c}")
    fields_ = pcb_fields(rep)
    if a.qty:
        fields_["qty"] = int(a.qty)
    print("\n[pcb]")
    for k, v in fields_.items():
        if k == "via_in_pad":
            print(f"# via_in_pad = {v}   (vias inside SMD pads; consider via_covering = \"epoxy_filled\")")
            continue
        print(f"{k} = {_toml_val(v)}")
    if a.qty:
        fields_.pop("via_in_pad", None)
        spec = PcbSpec.from_dict(fields_)
        print()
        print_quote(_pcb_title(spec), quote_pcb(spec, p), spec.qty * spec.boards_per_panel)


def cmd_check(a, p) -> None:
    obs = C.load_observations(a.obs)
    if not obs:
        print("no filled-in observations found")
        return
    rows = C.residuals(obs, p)
    print(f"{'quote':<44} {'item':<14} {'jlc':>9} {'model':>9} {'err%':>7}")
    worst = 0.0
    for o, k, act, pred in rows:
        err = (pred - act) / act * 100 if act else (0.0 if pred == 0 else float("inf"))
        worst = max(worst, abs(err))
        flag = "  <--" if abs(err) > a.tol else ""
        print(f"{o.name[:44]:<44} {k:<14} {act:>9.2f} {pred:>9.2f} {err:>6.1f}%{flag}")
    print(f"\n{len(obs)} quotes, {len(rows)} numbers, loss {C.loss(obs, p):.5f}, worst {worst:.1f}%")


def cmd_calibrate(a, p, doc, params_path) -> None:
    obs = C.load_observations(a.obs)
    if not obs:
        sys.exit("no filled-in observations found")
    paths = P.match(p, a.fit)
    if not paths:
        sys.exit(f"no numeric params match {a.fit}")
    n_numbers = sum(len(o.observed) for o in obs)
    print(f"fitting {len(paths)} params on {len(obs)} quotes ({n_numbers} numbers)...")
    if n_numbers < 2 * len(paths):
        print("  ! fewer than 2 numbers per param: the fit will be underdetermined; add more quotes")
    _, values, before, after = C.fit(obs, p, paths)
    for k in paths:
        print(f"  {k:<44} {P.get(p, k):>10.4g} -> {values[k]:>10.4g}")
    print(f"loss {before:.5f} -> {after:.5f}")
    if a.write:
        for k, v in values.items():
            P.set_(doc, k, round(v, 4))
        P.save(doc, params_path)
        print(f"wrote {params_path}")
    else:
        print("(dry run; pass --write to save)")


def cmd_bom(a, p) -> None:
    db = _db(a)
    st = B.analyze(a.bom, a.boards, p, db, a.cpl, pads_by_ref=_pads(a.design, a.gerbers), gerbers=a.gerbers)
    db.save()
    print_bom(st)
    print(f"SMT joints/board {st.smt_joints}, THT joints/board {st.tht_joints}, sides {st.sides}")
    print(f"unique: {st.unique_basic} basic, {st.unique_extended} extended, {st.unique_preferred} preferred")
    print(f"parts cost for {a.boards} boards: ${st.parts_cost:.2f}")


def cmd_parts(a, p) -> None:
    db = _db(a)
    for code in a.codes:
        info = db.get(code)
        if info is None:
            print(f"{code}: not cached / not an LCSC number")
            continue
        joints, guessed = info.joints()
        print(f"{info.lcsc}  {info.type or '?'}  {info.mfr}  [{info.package}]  {'THT' if info.tht else 'SMT'}  "
              f"{joints}{'?' if guessed else ''} joints  stock {info.stock}  moq {info.moq}")
        print(f"   {info.description}")
        ladder = "  ".join(f"{int(q)}+: ${pr:g}" for q, pr in info.ladder)
        print(f"   LCSC {ladder or '-'}   JLC ${info.jlc_price}")
        for e in info.errors:
            print(f"   ! {e}")
    db.save()


def main(argv: list[str] | None = None) -> None:
    ap = argparse.ArgumentParser(prog="jlcq", description="Offline JLCPCB PCB/PCBA cost estimator")
    ap.add_argument("--params", default=None, help="params file (default: repo params.toml)")
    sub = ap.add_subparsers(dest="cmd", required=True)

    s = sub.add_parser("pcb", help="quote a bare PCB from flags")
    s.add_argument("-s", "--set", action="append", metavar="KEY=VAL",
                   help="PcbSpec field, e.g. -s layers=4 -s size=80x60 -s finish=enig")
    s.add_argument("-q", "--qty", help="qty or comma list for a price-break table")

    s = sub.add_parser("quote", help="quote a job file (PCB + optional assembly + BOM)")
    s.add_argument("job", help="job TOML, Gerber zip/folder or .kicad_pcb")
    s.add_argument("--bom", help="production BOM CSV for a direct board quote")
    s.add_argument("--cpl", help="component placement CSV for a direct board quote")
    s.add_argument("-s", "--set", action="append", metavar="SECTION.KEY=VAL", help="override, e.g. pcba.tier=standard")
    s.add_argument("-q", "--qty", help="qty or comma list for a price-break table")

    s = sub.add_parser("bom", help="analyze a BOM CSV")
    s.add_argument("bom")
    s.add_argument("-n", "--boards", type=int, default=5)
    s.add_argument("--cpl", help="placement file, to find bottom-side parts")
    s.add_argument("--gerbers", help="gerber zip or folder, to count each part's pads")
    s.add_argument("--design", help=".kicad_pcb file, to count each part's pads (wins over --gerbers)")

    s = sub.add_parser("detect", help="read the PCB order options a board needs from its .kicad_pcb and/or gerbers")
    s.add_argument("files", nargs="+", help=".kicad_pcb, gerber zip or folder, .gbrjob")
    s.add_argument("-q", "--qty", help="also quote this many boards")

    s = sub.add_parser("parts", help="look up LCSC parts (price ladder, JLC type), caching them")
    s.add_argument("codes", nargs="+")

    s = sub.add_parser("check", help="model vs recorded JLC quotes")
    s.add_argument("obs", nargs="*", default=["observations"])
    s.add_argument("--tol", type=float, default=5.0, help="flag errors above this %%")

    s = sub.add_parser("calibrate", help="fit params to recorded quotes")
    s.add_argument("obs", nargs="*", default=["observations"])
    s.add_argument("-f", "--fit", action="append", required=True,
                   help="param glob, e.g. 'pcb.layers.2.area_tiers.*.rate' (repeatable)")
    s.add_argument("--write", action="store_true", help="save fitted values to the params file")

    s = sub.add_parser("probe", help="print a bare-PCB probe plan (no gerbers) to fill in from JLC's quote form")
    s.add_argument("--layers", type=int, default=2)

    s = sub.add_parser("boards", help="generate probe boards (gerber zips, BOM/CPL) + plans to upload to JLC")
    s.add_argument("-o", "--out", default="probe-boards")
    s.add_argument("--layers", default="1,2,4", help="layer counts for bare-PCB probes")
    s.add_argument("--only", choices=["all", "pcb", "pcba"], default="all")

    for name in ("quote", "bom", "parts"):
        sp = sub.choices[name]
        sp.add_argument("--offline", action="store_true", help="use only cached part data")
        sp.add_argument("--refresh", action="store_true", help="re-fetch part data even if cached")

    a = ap.parse_args(argv)
    params_path = Path(a.params) if a.params else P.DEFAULT_PARAMS
    doc = P.load(params_path)
    p = P.plain(doc)
    try:
        if a.cmd == "pcb":
            cmd_pcb(a, p)
        elif a.cmd == "quote":
            cmd_quote(a, p)
        elif a.cmd == "bom":
            cmd_bom(a, p)
        elif a.cmd == "parts":
            cmd_parts(a, p)
        elif a.cmd == "detect":
            cmd_detect(a, p)
        elif a.cmd == "check":
            cmd_check(a, p)
        elif a.cmd == "calibrate":
            cmd_calibrate(a, p, doc, params_path)
        elif a.cmd == "probe":
            print(probe.pcb_plan(a.layers))
        elif a.cmd == "boards":
            from .boards import generate
            files = generate(Path(a.out), [int(x) for x in a.layers.split(",")], a.only)
            zips = [f for f in files if f.suffix == ".zip"]
            plans = [f for f in files if f.name.startswith("plan-")]
            print(f"wrote {len(zips)} gerber zips under {a.out}/")
            for f in plans:
                print(f"  plan: {f}")
            print("Fill in a plan, then move it to observations/ and run `jlcq check`.")
    except (ValueError, OSError, zipfile.BadZipFile) as e:
        sys.exit(f"error: {e}")


if __name__ == "__main__":
    main()

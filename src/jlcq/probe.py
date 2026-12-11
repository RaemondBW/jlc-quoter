"""Generate a probe plan: a set of quotes to type into JLC's quote form, varying one
thing at a time so each parameter can be pinned down. Fill in `observed` and save it
under observations/."""

from __future__ import annotations

from datetime import date

SIZE_SWEEP = ["10x10", "50x50", "100x100", "100x101", "120x100", "150x100", "200x150", "300x200", "400x300"]
QTY_SWEEP = [5, 10, 15, 20, 30, 50, 100, 200, 500, 1000]
QTY_SWEEP_SMALL = [5, 30, 100, 500]
OPTIONS = [
    ("finish", "hasl_lead_free"), ("finish", "enig"),
    ("thickness", 0.8), ("thickness", 1.0), ("thickness", 1.2), ("thickness", 2.0),
    ("color", "black"), ("color", "white"),
    ("outer_copper_oz", 2), ("via_covering", "epoxy_filled"),
    ("min_hole_mm", 0.2), ("min_trace_mm", 0.09),
    ("castellated", True), ("gold_fingers", True), ("remove_order_number", True),
]


def _val(v) -> str:
    if isinstance(v, bool):
        return "true" if v else "false"
    if isinstance(v, str):
        return f'"{v}"'
    return str(v)


def _quote(name: str, layers: int, size: str, qty: int, extra: dict | None = None, gerbers: bool = False) -> str:
    lines = [
        "[[quote]]",
        f'name = "{name}"',
        *([f'gerber = "pcb/pcb-{layers}L-{size}.zip"'] if gerbers else []),
        f'date = "{date.today().isoformat()}"',
        'kind = "pcb"',
        "[quote.spec]",
        f"layers = {layers}",
        f'size = "{size}"',
        f"qty = {qty}",
    ]
    for k, v in (extra or {}).items():
        lines.append(f"{k} = {_val(v)}")
    lines += [
        "[quote.observed]  # copy JLC's breakdown; delete keys you don't see",
        "total = nan",
        "board = nan",
        "engineering = nan",
        "",
    ]
    return "\n".join(lines)


def pcb_plan(layers: int, gerbers: bool = False) -> str:
    out = [
        f"# Probe plan for {layers}-layer boards. Defaults unless stated: 1.6mm, green, HASL(leaded),",
        "# 1oz, tented vias, single design. Enter each spec in JLC's quote form, record the numbers,",
        "# and leave `nan` for anything you skip (skipped quotes are ignored).",
        "# Option surcharges show up in JLC's breakdown; record them as observed keys like",
        "# `opt.finish = 12.3` (see `jlcq pcb` output for key names).",
        "",
        "# --- size sweep (qty 5): finds promo limit and $/m^2 ---",
    ]
    out += [_quote(f"{layers}L {s} q5", layers, s, 5, gerbers=gerbers) for s in SIZE_SWEEP]
    out.append("# --- qty sweep at 100x100: area tiers ---")
    out += [_quote(f"{layers}L 100x100 q{q}", layers, "100x100", q, gerbers=gerbers) for q in QTY_SWEEP]
    out.append("# --- qty sweep at 200x150: area tiers with bigger boards ---")
    out += [_quote(f"{layers}L 200x150 q{q}", layers, "200x150", q, gerbers=gerbers) for q in QTY_SWEEP_SMALL]
    out.append("# --- options, one at a time, at 100x100 q5 and q100 (fixed vs per-area part) ---")
    for k, v in OPTIONS:
        for q in (5, 100):
            out.append(_quote(f"{layers}L 100x100 q{q} {k}={v}", layers, "100x100", q, {k: v}, gerbers=gerbers))
    return "\n".join(out)

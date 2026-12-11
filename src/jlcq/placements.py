"""Read JLC/KiCad placement CSVs and recognize centred footprints in plain Gerbers."""
from __future__ import annotations

import csv
import math
import re
from dataclasses import dataclass
from pathlib import Path

from . import gerbers


@dataclass(frozen=True)
class Placement:
    side: str
    x: float | None
    y: float | None
    angle: float


def _mm(s: str) -> float | None:
    m = re.fullmatch(r"([+-]?(?:\d+\.?\d*|\.\d+))\s*(mm|mil|in)?", s.lower())
    if m:
        return float(m[1]) * {"mil": .0254, "in": 25.4}.get(m[2], 1)
    return None


def read_cpl(path: str | Path | None) -> dict[str, Placement]:
    out = {}
    if not path:
        return out
    with open(path, newline="", encoding="utf-8-sig") as f:
        for row in csv.DictReader(f):
            r = {re.sub(r"[ _-]", "", k.lower()): (v or "").strip() for k, v in row.items() if k}
            ref = r.get("designator") or r.get("ref") or r.get("reference")
            if not ref:
                raise ValueError(f"{path}: missing CPL designator")
            if ref in out:
                raise ValueError(f"{path}: duplicate CPL designator {ref}")
            layer = r.get("layer") or r.get("side") or "top"
            side = "bottom" if layer.lower().startswith("b") else "top"
            x = _mm(r.get("midx") or r.get("posx") or r.get("centerx") or "")
            y = _mm(r.get("midy") or r.get("posy") or r.get("centery") or "")
            angle = float(r.get("rotation") or r.get("rot") or 0)
            out[ref] = Placement(side, x, y, angle)
    return out


def _point(s):
    return round(s.x, 2), round(s.y, 2)


def _regular(points):
    """A pair or two matching, evenly spaced rows centred on the CPL origin."""
    for row in (points, [(y, x) for x, y in points]):
        h = max(y for x, y in row)
        if h < .1 or any(abs(abs(y) - h) > .03 for x, y in row):
            continue
        left = sorted(x for x, y in row if y < 0)
        right = sorted(x for x, y in row if y > 0)
        if len(left) != len(right) or abs(left[0] + left[-1]) > .03:
            continue
        if any(abs(a - b) > .03 for a, b in zip(left, right)):
            continue
        if len(left) == 1:
            return True
        pitch = (left[-1] - left[0]) / (len(left) - 1)
        if pitch >= .2 and all(abs(x - left[0] - i*pitch) < .03 for i, x in enumerate(left)):
            return True
    return False


def infer_pads(path, placements: dict[str, Placement]) -> dict[str, int]:
    """Require aligned layers, independent copper lands and an isolated pattern.
    Never assign all pads by nearest origin. Reject clusters claimed by another origin.
    """
    layers = gerbers.load(path)
    holes = {_point(h) for l in layers for h in l.holes if h.plated and h.d >= .5}
    counts = {}
    for side in ("top", "bottom"):
        def centres(role):
            return {_point(s) for l in layers if l.side == side and l.role == role
                    for s in l.shapes if s.dark and s.kind in ("flash", "region")}
        exposed = centres("copper") & centres("mask")
        paste = centres("paste")
        lands = exposed & paste
        mask_sizes = {_point(s): (s.w, s.h) for l in layers if l.side == side and l.role == "mask"
                      for s in l.shapes if s.dark and s.kind == "flash"}
        locs = {ref: p for ref, p in placements.items()
                if p.side == side and p.x is not None and p.y is not None}
        for ref, p in locs.items():
            origin = _point(p)
            if ref.upper().startswith("TP") and origin in exposed:
                # Excellon inch rounding can shift the drill a few microns.
                if origin in lands or any(math.hypot(x-p.x, y-p.y) < .01 for x, y in holes):
                    counts[ref] = 1
                continue
            angle = math.radians(p.angle)
            c, s = math.cos(angle), math.sin(angle)

            def local(x, y):
                x, y = x - p.x, y - p.y
                return x*c + y*s, y*c - x*s

            centre = 0
            if origin in exposed:
                w, h = mask_sizes.get(origin, (0, 0))
                if not any(abs(x-p.x) < w/2 and abs(y-p.y) < h/2 for x, y in paste):
                    continue
                centre = 1
            # Use a square in the footprint frame. A circular search can
            # accept just the inner pins of a dual-row IC.
            candidates = (local(x, y) for x, y in lands if (x, y) != origin
                          and abs(x-p.x) <= 21 and abs(y-p.y) <= 21)
            nearby = sorted((max(map(abs, pt)), pt) for pt in candidates)
            if len(nearby) < 2:
                continue
            matches = []
            for n in range(2, min(128, len(nearby)) + 1, 2):
                radius = nearby[n-1][0]
                if radius > 14 or (n == 2 and radius > 2.5):
                    continue
                if n < len(nearby) and nearby[n][0] < radius + .35:
                    continue
                points = [pt for _, pt in nearby[:n]]
                if _regular(points):
                    matches.append((n, radius))
            if len(matches) != 1:
                continue
            n, radius = matches[-1]
            if any(max(map(abs, local(q.x, q.y))) <= radius + .35
                   for other, q in locs.items() if other != ref):
                continue
            counts[ref] = n + centre
    return counts

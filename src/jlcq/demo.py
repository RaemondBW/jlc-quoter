"""Illustrative controller layout and BOM used in the introductory report."""
import csv
import tempfile
from pathlib import Path


def populate(ws):
    parts = [
        ("R", 8, "10 kΩ resistor", .010), ("R", 6, "1 kΩ resistor", .010),
        ("R", 4, "47 Ω resistor", .010), ("C", 4, "1 µF capacitor", .020),
        ("C", 3, "100 nF capacitor", .010), ("C", 2, "10 µF capacitor", .020),
        ("D", 2, "Status LED", .030), ("D", 1, "Schottky diode", .110),
        ("U", 1, "Controller · QFP-48", 1.75), ("U", 1, "Flash memory · SOIC-8", .45),
        ("U", 1, "Regulator · SOIC-8", .65), ("J", 1, "Four-pin header", .30)]
    pads, traces, holes, vias = [], [], [], []
    refs = {}
    with tempfile.NamedTemporaryFile(mode="w", dir=ws.root, suffix=".csv", delete=False, newline="") as f:
        writer = csv.writer(f)
        writer.writerow("part,designator,comment,type,joints,mount,unit_price,extra".split(","))
        for i, (prefix, qty, desc, price) in enumerate(parts):
            names = []
            for _ in range(qty):
                n = refs.get(prefix, 0) + 1
                refs[prefix] = n
                ref = f"{prefix}{n}"
                names.append(ref)
                if i < 8:
                    j = sum(refs.get(k, 0) for k in "RCD") - 1
                    x, y = [(12, 10), (12, 49), (10, 20)][j // 10]
                    x += 6.2*(j % 10) if j < 20 else (j % 2)*6
                    y += 4.3*((j-20)//2) if j >= 20 else 0
                    side = "F"
                    for offset in (-1.1, 1.1):
                        pads.append([side, x+offset, y, 1.1, 1.7, 0, "rect", ref])
                    vias.append([x, y+2, .75, .35])
                    traces.append([side, .3, [[x+1.1,y],[x+1.1,y+1],[x,y+2]]])
                elif i == 8:
                    for k in range(12):
                        for dx, dy in [(1,0),(0,1),(-1,0),(0,-1)]:
                            x, y = 36+dx*8+dy*(k-5.5), 30+dy*8+dx*(k-5.5)
                            pads.append(["F", x, y, 2 if dx else .48, .48 if dx else 2, 0, "rect", ref])
                            end = [x+dx*(4+k*.38)+dy*(k-5.5)*.7, y+dy*(4+k*.38)+dx*(k-5.5)*.7]
                            traces.append(["F", .26, [[x,y],[x+dx*3,y+dy*3],end]])
                            vias.append([*end, .72, .32])
                elif i < 11:
                    for k in range(4):
                        for x in (53,60):
                            pads.append(["F",x,(18 if i==9 else 34)+1.6*k,2,.8,0,"rect",ref])
                else:
                    for k in range(4):
                        y = 25+2.54*k
                        holes.append([71,y,1])
                        for side in "FB":
                            pads.append([side,71,y,2,2,0,"circle",ref])
                            traces.append([side,.4,[[71,y],[66,y],[60,y+(-7 if k<2 else 7)]]])
            writer.writerow([f"Demo-{i+1:02}", ",".join(names), desc, "basic" if i < 8 else "extended",
                             (2 if i < 8 else [48,8,8,4][i-8]),
                             "tht" if i==11 else "smt", price, 0])
    holes.extend([[x,y,3.2] for x in (5,75) for y in (5,55)])
    ws.files = {"bom": Path(f.name).name}
    ws.artwork = dict(width=80,height=60,pads=pads,drills=holes,vias=vias,tracks=traces,
                      loops=[[[2,0],[78,0],[80,2],[80,58],[78,60],[2,60],[0,58],[0,2],[2,0]]])

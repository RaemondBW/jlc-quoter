"""Build the static site with only the browser app, pricing code and public runtime."""
import argparse
import base64
import hashlib
import json
import shutil
import zipfile
from pathlib import Path

from jlcq import params

SRC = Path(__file__).resolve().parents[1] / "src/jlcq"
WEB = SRC / "web"


def review_page():
    """A self-contained viewer with a pinned script and no external resources."""
    html = (WEB / "index.html").read_text()
    script = (WEB / "review.js").read_text() + "\nfunction startViewer(){\n" + (WEB / "app.js").read_text() + "\n}"
    digest = base64.b64encode(hashlib.sha256(script.encode()).digest()).decode()
    policy = f"default-src 'none'; script-src 'sha256-{digest}'; style-src 'unsafe-inline'; base-uri 'none'; form-action 'none'"
    html = html.replace("<head>", f'''<head><meta http-equiv="Content-Security-Policy" content="{policy}">''')
    html = html.replace('<link rel="stylesheet" href="style.css">', "<style>" + (WEB / "style.css").read_text() + "</style>")
    return html.replace('<script src="app.js"></script>',
                        '<script type="application/octet-stream" id="packed"></script><script>' + script + '</script>')


def build(dest: Path, runtime: Path):
    if json.loads((runtime / "package.json").read_text())["version"] != "0.27.7":
        raise ValueError("Use pyodide@0.27.7")
    dest.mkdir(exist_ok=True, parents=True)
    (dest / ".nojekyll").touch()
    (dest / "runtime").mkdir(exist_ok=True)
    for name in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
        shutil.copyfile(runtime / name, dest / "runtime" / name)
    shutil.copyfile(WEB / "LICENSE-pyodide.txt", dest / "runtime/LICENSE.txt")
    (dest / "runtime/SOURCE.txt").write_text("Pyodide 0.27.7, MPL-2.0. Source: https://github.com/pyodide/pyodide/tree/0.27.7\n")
    for name in ("app.js", "browser.js", "style.css", "llms.txt", "engine-worker.js"):
        shutil.copyfile(WEB / name, dest / name)
    html = (WEB / "index.html").read_text().replace("<!-- browser runtime -->", '<script src="browser.js"></script>')
    css_version = hashlib.sha256((WEB / "style.css").read_bytes()).hexdigest()[:12]
    html = html.replace('href="style.css"', f'href="style.css?v={css_version}"')
    html = html.replace("Local workspace", "In-browser workspace").replace(
        "Component prices come from the local parts cache or the BOM.",
        "Online lookup sends only LCSC part numbers to JLCSearch. Stock may be unknown. Optionally add a local parts catalog JSON. BOM prices override catalog prices.")
    html = html.replace('accept=".zip,.kicad_pcb,.csv"', 'accept=".zip,.kicad_pcb,.csv,.json"')
    html = html.replace("<!-- lookup -->", '<label class="lookup"><input id="lookup" type="checkbox" checked> Look up LCSC parts online</label>')
    (dest / "index.html").write_text(html)
    (dest / "review.html").write_text(review_page())
    with zipfile.ZipFile(dest / "engine.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        for module in ("__init__", "jobs", "model", "web", "reports", "demo", "bom", "parts", "pads", "placements", "detect", "gerbers"):
            z.write(SRC / (module + ".py"), "jlcq/" + module + ".py")
        for name in ("board.json", "catalog.json", "bom.csv", "positions.csv", "NOTICE", "LICENSE", "Apache-2.0.txt"):
            z.write(SRC / "sweep" / name, "jlcq/sweep/" + name)
        z.write(WEB / "browser_engine.py", "browser_engine.py")
        z.writestr("rates.json", json.dumps(params.plain(params.load())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("runtime", type=Path, help="path to node_modules/pyodide")
    args = parser.parse_args()
    build(args.output, args.runtime)

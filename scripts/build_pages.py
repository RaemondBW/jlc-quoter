"""Build the static site with only the browser app, pricing code and public runtime."""
import argparse
import json
import shutil
import zipfile
from pathlib import Path

from jlcq import params

SRC = Path(__file__).resolve().parents[1] / "src/jlcq"
WEB = SRC / "web"


def build(dest: Path, runtime: Path, endpoint=""):
    if json.loads((runtime / "package.json").read_text())["version"] != "0.27.7":
        raise ValueError("Use pyodide@0.27.7")
    dest.mkdir(exist_ok=True, parents=True)
    (dest / ".nojekyll").touch()
    (dest / "runtime").mkdir(exist_ok=True)
    for name in ("pyodide.js", "pyodide.asm.js", "pyodide.asm.wasm", "python_stdlib.zip", "pyodide-lock.json"):
        shutil.copyfile(runtime / name, dest / "runtime" / name)
    shutil.copyfile(WEB / "LICENSE-pyodide.txt", dest / "runtime/LICENSE.txt")
    (dest / "runtime/SOURCE.txt").write_text("Pyodide 0.27.7, MPL-2.0. Source: https://github.com/pyodide/pyodide/tree/0.27.7\n")
    for name in ("app.js", "style.css", "llms.txt", "engine-worker.js"):
        shutil.copyfile(WEB / name, dest / name)
    browser = (WEB / "browser.js").read_text().replace('const pricingEndpoint = "";',
        "const pricingEndpoint = " + json.dumps(endpoint.rstrip("/")) + ";")
    (dest / "browser.js").write_text(browser)
    html = (WEB / "index.html").read_text().replace("<!-- browser runtime -->", '<script src="browser.js"></script>')
    html = html.replace("Local workspace", "In-browser workspace").replace(
        "Component prices come from the local parts cache or the BOM.",
        "Online lookup sends only LCSC part numbers to the pricing service or JLCSearch. BOM prices override catalog prices.")
    html = html.replace("<!-- lookup -->", '<label class="lookup"><input id="lookup" type="checkbox" checked> Look up LCSC parts online</label>')
    (dest / "index.html").write_text(html)
    with zipfile.ZipFile(dest / "engine.zip", "w", compression=zipfile.ZIP_DEFLATED) as z:
        for module in ("__init__", "jobs", "model", "web", "reports", "demo", "bom", "parts", "pads", "placements", "detect", "gerbers"):
            z.write(SRC / (module + ".py"), "jlcq/" + module + ".py")
        z.write(WEB / "browser_engine.py", "browser_engine.py")
        z.writestr("rates.json", json.dumps(params.plain(params.load())))


if __name__ == "__main__":
    parser = argparse.ArgumentParser()
    parser.add_argument("output", type=Path)
    parser.add_argument("runtime", type=Path, help="path to node_modules/pyodide")
    parser.add_argument("--endpoint", default="")
    args = parser.parse_args()
    build(args.output, args.runtime, args.endpoint)

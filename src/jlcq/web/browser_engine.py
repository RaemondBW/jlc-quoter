"""Runs inside the browser worker's in-memory filesystem."""
import json
import tempfile
from pathlib import Path

from jlcq.web import Workspace
from jlcq.reports import analyze, reprice

params = json.loads(Path("rates.json").read_text())


workspace = None


def call(method, payload):
    global workspace
    data = json.loads(payload)
    if method == "reprice":
        return json.dumps(reprice(workspace, data["changes"]))
    if method != "report":
        raise ValueError("Unsupported request")
    with tempfile.TemporaryDirectory() as temp:
        ws = Workspace(Path(temp), params)
        result = analyze(ws, data)
        workspace = ws
        return json.dumps(result)

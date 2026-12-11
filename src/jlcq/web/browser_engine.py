"""Runs inside the browser worker's in-memory filesystem."""
import json
import tempfile
from pathlib import Path

from jlcq.web import Workspace, schema

params = json.loads(Path("rates.json").read_text())
sessions = {}


def call(method, payload):
    data = json.loads(payload)
    if method == "schema":
        return json.dumps(schema(params))
    if method == "start":
        root = Path(tempfile.mkdtemp())
        sessions[root.name] = Workspace(root, params)
        return json.dumps({"token": root.name})
    workspace = sessions[data["token"]]
    methods = {"quote": workspace.quote, "upload": workspace.upload, "alternatives": workspace.alternatives}
    return json.dumps(methods[method](data))

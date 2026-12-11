"""Load, address and save the pricing parameter tree (params.toml)."""

from __future__ import annotations

import fnmatch
from pathlib import Path
from typing import Any, Iterator

import tomlkit

DEFAULT_PARAMS = Path(__file__).resolve().parents[2] / "params.toml"


def load(path: str | Path | None = None) -> tomlkit.TOMLDocument:
    return tomlkit.parse(Path(path or DEFAULT_PARAMS).read_text())


def save(doc: tomlkit.TOMLDocument, path: str | Path | None = None) -> None:
    Path(path or DEFAULT_PARAMS).write_text(tomlkit.dumps(doc))


def plain(doc: Any) -> Any:
    """tomlkit document -> plain dict/list/float tree (fast to read in the model)."""
    if hasattr(doc, "unwrap"):
        return doc.unwrap()
    return doc


def _child(node: Any, part: str) -> Any:
    if isinstance(node, list):
        return node[int(part)]
    return node[part]


def get(tree: Any, path: str) -> Any:
    node = tree
    for part in path.split("."):
        node = _child(node, part)
    return node


def set_(tree: Any, path: str, value: Any) -> None:
    parts = path.split(".")
    node = tree
    for part in parts[:-1]:
        node = _child(node, part)
    last = parts[-1]
    if isinstance(node, list):
        node[int(last)] = value
    else:
        node[last] = value


def numeric_leaves(tree: Any, prefix: str = "") -> Iterator[str]:
    if isinstance(tree, dict):
        items = tree.items()
    elif isinstance(tree, list):
        items = ((str(i), v) for i, v in enumerate(tree))
    else:
        return
    for k, v in items:
        path = f"{prefix}.{k}" if prefix else str(k)
        if isinstance(v, bool):
            continue
        if isinstance(v, (int, float)):
            yield path
        else:
            yield from numeric_leaves(v, path)


def match(tree: Any, patterns: list[str]) -> list[str]:
    """Numeric leaf paths matching any glob pattern (`*` matches within one path segment)."""
    leaves = list(numeric_leaves(tree))
    out: list[str] = []
    for pat in patterns:
        pat_parts = pat.split(".")
        for leaf in leaves:
            leaf_parts = leaf.split(".")
            if len(leaf_parts) == len(pat_parts) and all(
                fnmatch.fnmatchcase(a, b) for a, b in zip(leaf_parts, pat_parts)
            ):
                if leaf not in out:
                    out.append(leaf)
    return out

"""CLI for Relation Toolkit research graphs."""
from __future__ import annotations

import argparse
import json
import stat
from pathlib import Path

from .engine import MAX_GRAPH_BYTES, build_graph_package, find_path, summarize_graph, validate_graph


def _unique_object(pairs):
    result = {}
    for key, value in pairs:
        if key in result:
            raise ValueError("duplicate_graph_json_key")
        result[key] = value
    return result


def _load_graph(path: Path):
    try:
        info = path.lstat()
    except OSError as exc:
        raise ValueError("graph_file_unavailable") from exc
    if stat.S_ISLNK(info.st_mode) or not stat.S_ISREG(info.st_mode):
        raise ValueError("graph_file_must_be_regular_file")
    if info.st_size < 1 or info.st_size > MAX_GRAPH_BYTES:
        raise ValueError("graph_size_invalid")
    try:
        with path.open("r", encoding="utf-8") as stream:
            return json.load(stream, object_pairs_hook=_unique_object)
    except (OSError, UnicodeError, json.JSONDecodeError, RecursionError) as exc:
        raise ValueError("graph_json_invalid") from exc


def main() -> int:
    parser = argparse.ArgumentParser(description="Validate, analyze and package research knowledge graphs.")
    sub = parser.add_subparsers(dest="command", required=True)
    validate = sub.add_parser("validate")
    validate.add_argument("graph", type=Path)
    summary = sub.add_parser("summary")
    summary.add_argument("graph", type=Path)
    path = sub.add_parser("path")
    path.add_argument("graph", type=Path)
    path.add_argument("start")
    path.add_argument("goal")
    build = sub.add_parser("build")
    build.add_argument("graph", type=Path)
    build.add_argument("--output", required=True, type=Path)
    args = parser.parse_args()
    try:
        data = _load_graph(args.graph)
        if args.command == "validate":
            result = {"valid": True, "graph_id": validate_graph(data)["graph_id"]}
        elif args.command == "summary":
            result = summarize_graph(data)
        elif args.command == "path":
            result = {"path": find_path(data, args.start, args.goal)}
        else:
            result = build_graph_package(data, args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError) as exc:
        parser.exit(2, f"RELATION_ERROR: {type(exc).__name__}: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

"""CLI for Relation Toolkit research graphs."""
from __future__ import annotations

import argparse
import json
from pathlib import Path

from .engine import MAX_GRAPH_BYTES, build_graph_package, find_path, summarize_graph, validate_graph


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
        payload = args.graph.read_bytes()
        if len(payload) > MAX_GRAPH_BYTES:
            raise ValueError("graph_size_limit")
        data = json.loads(payload.decode("utf-8"))
        if args.command == "validate":
            result = {"valid": True, "graph_id": validate_graph(data)["graph_id"]}
        elif args.command == "summary":
            result = summarize_graph(data)
        elif args.command == "path":
            result = {"path": find_path(data, args.start, args.goal)}
        else:
            result = build_graph_package(data, args.output)
        print(json.dumps(result, ensure_ascii=False, indent=2))
    except (OSError, ValueError, json.JSONDecodeError) as exc:
        parser.exit(2, f"RELATION_ERROR: {type(exc).__name__}: {exc}\n")
    return 0


if __name__ == "__main__":
    raise SystemExit(main())

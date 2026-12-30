"""Validate and package research knowledge graphs with provenance.

No network or external services are used. A graph is only as reliable as its
supplied source records; inferred relations must be labelled as such.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import date, datetime, timezone
from hashlib import sha256
import json
from pathlib import Path
import re
from typing import Any
from urllib.parse import urlparse

SAFE_ID = re.compile(r"^[A-Za-z0-9][A-Za-z0-9._:-]{0,79}$")
MAX_GRAPH_BYTES = 10 * 1024 * 1024
MAX_SOURCES = 1_000
MAX_NODES = 10_000
MAX_EDGES = 20_000
MAX_FIELD_CHARS = 20_000
MAX_URL_CHARS = 2_048
RELATION_TYPES = {
    "supports", "contradicts", "cites", "derived_from", "part_of", "instance_of",
    "related_to", "causes", "measures", "compares_with", "implements",
    "depends_on", "produced_by", "evaluates", "mentions",
}


class RelationError(ValueError):
    """Invalid graph structure, unresolved evidence, or unsafe output request."""


def _required_text(value: Any, field: str, *, max_length: int = MAX_FIELD_CHARS) -> str:
    if not isinstance(value, str) or not value.strip():
        raise RelationError(field + "_required")
    result = value.strip()
    if len(result) > max_length:
        raise RelationError(field + "_too_long")
    return result


def _safe_id(value: Any, field: str) -> str:
    text = _required_text(value, field)
    if not SAFE_ID.fullmatch(text):
        raise RelationError(field + "_invalid")
    return text


def validate_graph(graph: dict[str, Any]) -> dict[str, Any]:
    """Validate endpoints and evidence links, then normalize for reproducibility."""
    if not isinstance(graph, dict) or graph.get("schema_version") != "1.0":
        raise RelationError("graph_schema_version_unsupported")
    try:
        encoded_size = len(json.dumps(graph, ensure_ascii=False, separators=(",", ":"), allow_nan=False).encode("utf-8"))
    except (TypeError, ValueError) as exc:
        raise RelationError("graph_must_be_json_compatible") from exc
    if encoded_size > MAX_GRAPH_BYTES:
        raise RelationError("graph_size_limit")
    graph_id = _safe_id(graph.get("graph_id"), "graph_id")
    title = _required_text(graph.get("title"), "title")
    domain = _required_text(graph.get("domain"), "domain")
    description_value = graph.get("description", "")
    if not isinstance(description_value, str) or len(description_value) > MAX_FIELD_CHARS:
        raise RelationError("description_must_be_bounded_string")
    description = description_value.strip()

    sources = graph.get("sources")
    if not isinstance(sources, list) or len(sources) > MAX_SOURCES:
        raise RelationError("sources_must_be_list_within_limit")
    source_map: dict[str, dict[str, Any]] = {}
    for index, source in enumerate(sources):
        if not isinstance(source, dict):
            raise RelationError(f"source_{index}_must_be_object")
        source_id = _safe_id(source.get("id"), f"source_{index}_id")
        if source_id in source_map:
            raise RelationError("duplicate_source_id")
        source_title = _required_text(source.get("title"), f"source_{source_id}_title")
        url = _required_text(source.get("url"), f"source_{source_id}_url", max_length=MAX_URL_CHARS)
        try:
            parsed = urlparse(url)
            hostname = parsed.hostname
            parsed.port  # Force validation of malformed or out-of-range ports.
        except ValueError as exc:
            raise RelationError(f"source_{source_id}_url_invalid") from exc
        if (
            parsed.scheme != "https"
            or not hostname
            or parsed.username is not None
            or parsed.password is not None
            or any(character.isspace() or ord(character) < 33 for character in url)
        ):
            raise RelationError(f"source_{source_id}_url_must_be_https_public")
        accessed_at = _required_text(source.get("accessed_at"), f"source_{source_id}_accessed_at")
        try:
            date.fromisoformat(accessed_at)
        except ValueError as exc:
            raise RelationError(f"source_{source_id}_accessed_at_invalid") from exc
        source_map[source_id] = {
            "id": source_id,
            "title": source_title,
            "url": url,
            "accessed_at": accessed_at,
            "source_type": str(source.get("source_type", "unspecified")).strip() or "unspecified",
            "license": str(source.get("license", "unspecified")).strip() or "unspecified",
        }

    nodes = graph.get("nodes")
    edges = graph.get("edges")
    if (
        not isinstance(nodes, list) or len(nodes) > MAX_NODES
        or not isinstance(edges, list) or len(edges) > MAX_EDGES
    ):
        raise RelationError("nodes_and_edges_must_be_lists_within_limits")
    node_map: dict[str, dict[str, Any]] = {}
    for index, node in enumerate(nodes):
        if not isinstance(node, dict):
            raise RelationError(f"node_{index}_must_be_object")
        node_id = _safe_id(node.get("id"), f"node_{index}_id")
        if node_id in node_map:
            raise RelationError("duplicate_node_id")
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            raise RelationError(f"node_{node_id}_properties_must_be_object")
        evidence = node.get("source_ids", [])
        if not isinstance(evidence, list) or any(item not in source_map for item in evidence):
            raise RelationError(f"node_{node_id}_source_reference_invalid")
        node_map[node_id] = {
            "id": node_id,
            "type": _required_text(node.get("type"), f"node_{node_id}_type"),
            "label": _required_text(node.get("label"), f"node_{node_id}_label"),
            "properties": properties,
            "source_ids": sorted(set(evidence)),
        }

    edge_ids: set[str] = set()
    normalized_edges = []
    for index, edge in enumerate(edges):
        if not isinstance(edge, dict):
            raise RelationError(f"edge_{index}_must_be_object")
        edge_id = _safe_id(edge.get("id"), f"edge_{index}_id")
        if edge_id in edge_ids:
            raise RelationError("duplicate_edge_id")
        edge_ids.add(edge_id)
        source_node = _safe_id(edge.get("source"), f"edge_{edge_id}_source")
        target_node = _safe_id(edge.get("target"), f"edge_{edge_id}_target")
        if source_node not in node_map or target_node not in node_map:
            raise RelationError(f"edge_{edge_id}_has_unresolved_endpoint")
        relation = _required_text(edge.get("relation"), f"edge_{edge_id}_relation")
        if relation not in RELATION_TYPES:
            raise RelationError(f"edge_{edge_id}_relation_unsupported")
        evidence = edge.get("source_ids")
        if not isinstance(evidence, list) or not evidence or any(item not in source_map for item in evidence):
            raise RelationError(f"edge_{edge_id}_must_reference_known_sources")
        confidence = edge.get("confidence")
        if confidence is not None:
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
                raise RelationError(f"edge_{edge_id}_confidence_out_of_range")
        normalized_edges.append({
            "id": edge_id,
            "source": source_node,
            "target": target_node,
            "relation": relation,
            "source_ids": sorted(set(evidence)),
            "confidence": confidence,
            "assertion_status": str(edge.get("assertion_status", "research_assertion")).strip() or "research_assertion",
        })

    return {
        "schema_version": "1.0",
        "graph_id": graph_id,
        "title": title,
        "domain": domain,
        "description": description,
        "sources": sorted(source_map.values(), key=lambda value: value["id"]),
        "nodes": sorted(node_map.values(), key=lambda value: value["id"]),
        "edges": sorted(normalized_edges, key=lambda value: value["id"]),
    }


def find_path(graph: dict[str, Any], start: str, goal: str) -> list[str] | None:
    """Find a shortest directed path by breadth-first search."""
    data = validate_graph(graph)
    known = {node["id"] for node in data["nodes"]}
    if start not in known or goal not in known:
        raise RelationError("path_endpoint_unknown")
    adjacency: dict[str, list[str]] = defaultdict(list)
    for edge in data["edges"]:
        adjacency[edge["source"]].append(edge["target"])
    # Store one predecessor per node instead of copying the full path into
    # every queue entry. This keeps BFS memory proportional to graph size.
    previous: dict[str, str | None] = {start: None}
    queue = deque([start])
    while queue:
        current = queue.popleft()
        if current == goal:
            path = []
            cursor: str | None = goal
            while cursor is not None:
                path.append(cursor)
                cursor = previous[cursor]
            return list(reversed(path))
        for neighbor in sorted(adjacency[current]):
            if neighbor not in previous:
                previous[neighbor] = current
                queue.append(neighbor)
    return None


def summarize_graph(graph: dict[str, Any]) -> dict[str, Any]:
    data = validate_graph(graph)
    nodes = {node["id"] for node in data["nodes"]}
    connected = set()
    for edge in data["edges"]:
        connected.add(edge["source"])
        connected.add(edge["target"])
    return {
        "graph_id": data["graph_id"],
        "node_count": len(nodes),
        "edge_count": len(data["edges"]),
        "source_count": len(data["sources"]),
        "isolated_nodes": sorted(nodes - connected),
        "relation_types": sorted({edge["relation"] for edge in data["edges"]}),
    }


def render_report(graph: dict[str, Any]) -> str:
    data = validate_graph(graph)
    summary = summarize_graph(data)
    lines = [
        f"# {data['title']}", "",
        f"**Graph ID:** `{data['graph_id']}`  ",
        f"**Domain:** {data['domain']}  ",
        f"**Nodes:** {summary['node_count']} · **Relations:** {summary['edge_count']} · **Sources:** {summary['source_count']}", "",
        data["description"], "",
        "## Entities", "",
    ]
    for node in data["nodes"]:
        lines.append(f"- **{node['id']} — {node['label']}** ({node['type']})")
        if node["source_ids"]:
            lines.append("  - Evidence: " + ", ".join(f"[{item}]" for item in node["source_ids"]))
    lines.extend(["", "## Relations", ""])
    for edge in data["edges"]:
        confidence = "" if edge["confidence"] is None else f"; confidence={edge['confidence']}"
        evidence = ", ".join(f"[{item}]" for item in edge["source_ids"])
        lines.append(
            f"- **{edge['source']}** — *{edge['relation']}* → **{edge['target']}** "
            f"(evidence: {evidence}{confidence}; status: {edge['assertion_status']})"
        )
    lines.extend(["", "## Sources", ""])
    for source in data["sources"]:
        lines.append(f"- **[{source['id']}]** {source['title']}. {source['url']} (accessed {source['accessed_at']}; license: {source['license']}).")
    lines.extend(["", "## Structural checks", ""])
    lines.append(f"- Isolated nodes: {', '.join(summary['isolated_nodes']) if summary['isolated_nodes'] else 'none'}")
    lines.append("- Relation endpoint and evidence references: valid")
    lines.extend([
        "", "## Interpretation note", "",
        "The graph records supplied entities and asserted relationships. "
        "A valid structure does not prove that an assertion is factually true; "
        "review source quality and assertion status separately.", "",
    ])
    return "\n".join(lines)


def build_graph_package(graph: dict[str, Any], output_dir: str | Path) -> dict[str, Any]:
    data = validate_graph(graph)
    output = Path(output_dir)
    if output.exists() or output.is_symlink():
        raise FileExistsError("output_directory_must_not_exist")
    output.mkdir(parents=True, exist_ok=False)
    graph_bytes = (json.dumps(data, ensure_ascii=False, indent=2, sort_keys=True) + "\n").encode()
    report_bytes = (render_report(data) + "\n").encode()
    files = {"knowledge-graph.json": graph_bytes, "knowledge-graph-report.md": report_bytes}
    entries = []
    for name, content in files.items():
        (output / name).write_bytes(content)
        entries.append({"path": name, "bytes": len(content), "sha256": sha256(content).hexdigest()})
    manifest = {
        "schema_version": "1.0",
        "graph_id": data["graph_id"],
        "artifact_type": "research-knowledge-graph",
        "summary": summarize_graph(data),
        "files": sorted(entries, key=lambda item: item["path"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = output / "ARTIFACT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"output_dir": str(output), "file_count": len(files), "manifest": str(manifest_path), "summary": manifest["summary"]}

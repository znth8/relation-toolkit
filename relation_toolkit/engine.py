"""Validate and package research knowledge graphs with provenance.

No network or external services are used. A graph is only as reliable as its
supplied source records; inferred relations must be labelled as such.
"""
from __future__ import annotations

from collections import defaultdict, deque
from datetime import date, datetime, timezone
from hashlib import sha256
import ipaddress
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
DATA_CLASSIFICATIONS = {"public", "synthetic"}
ASSERTION_STATUSES = {"source_based", "research_assertion", "inferred", "hypothesis", "unverified"}
SENSITIVE_KEY = re.compile(r"(?:^|[_-])(api[_-]?key|access[_-]?token|token|secret|password|credential|private[_-]?key|authorization|cookie)(?:$|[_-])", re.I)
SECRET_PATTERNS = (
    r"-----BEGIN (?:RSA |EC |OPENSSH )?PRIVATE KEY-----",
    r"\b(?:gh[pousr]_|github_pat_|AIza)[A-Za-z0-9_-]{16,}",
    r"\bAKIA[0-9A-Z]{16}\b",
    r"\bBearer\s+\S{16,}",
    r"(?i)(?:api[_-]?key|access[_-]?token|password)\s*[:=]\s*[^\s]{8,}",
)
GRAPH_FIELDS = {"schema_version", "graph_id", "title", "domain", "description", "data_classification", "sources", "nodes", "edges"}
SOURCE_FIELDS = {"id", "title", "url", "accessed_at", "source_type", "license"}
NODE_FIELDS = {"id", "type", "label", "properties", "source_ids"}
EDGE_FIELDS = {"id", "source", "target", "relation", "source_ids", "confidence", "assertion_status"}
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


def _contains_sensitive(value: Any) -> bool:
    if isinstance(value, dict):
        return any(SENSITIVE_KEY.search(str(key)) or _contains_sensitive(child) for key, child in value.items())
    if isinstance(value, list):
        return any(_contains_sensitive(child) for child in value)
    if isinstance(value, str):
        return any(re.search(pattern, value, re.I) for pattern in SECRET_PATTERNS)
    return False


def _validate_source_url(url: str, source_id: str) -> None:
    try:
        parsed = urlparse(url)
        hostname = parsed.hostname
        parsed.port
    except ValueError as exc:
        raise RelationError(f"source_{source_id}_url_invalid") from exc
    if parsed.scheme != "https" or not hostname or parsed.username is not None or parsed.password is not None:
        raise RelationError(f"source_{source_id}_url_must_be_https_public")
    if any(character.isspace() or ord(character) < 33 for character in url):
        raise RelationError(f"source_{source_id}_url_invalid")
    host = hostname.rstrip(".").lower()
    if host in {"localhost", "metadata.google.internal"} or host.endswith((".localhost", ".local", ".internal", ".test", ".invalid")):
        raise RelationError(f"source_{source_id}_url_must_be_public_host")
    try:
        address = ipaddress.ip_address(host)
    except ValueError:
        address = None
    if address is not None and not address.is_global:
        raise RelationError(f"source_{source_id}_url_must_be_public_host")


def _validate_source_references(value: Any, source_map: dict[str, Any], field: str, *, required: bool) -> list[str]:
    if not isinstance(value, list) or (required and not value):
        raise RelationError(field + "_invalid")
    if any(not isinstance(item, str) or item not in source_map for item in value):
        raise RelationError(field + "_invalid")
    return sorted(set(value))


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
    if _contains_sensitive(graph):
        raise RelationError("graph_contains_sensitive_content")
    if set(graph) - GRAPH_FIELDS:
        raise RelationError("graph_contains_unknown_fields")
    if GRAPH_FIELDS - set(graph):
        raise RelationError("graph_missing_required_fields")
    classification = graph.get("data_classification")
    if not isinstance(classification, str) or classification not in DATA_CLASSIFICATIONS:
        raise RelationError("data_classification_must_be_public_or_synthetic")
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
        if not isinstance(source, dict) or set(source) - SOURCE_FIELDS:
            raise RelationError(f"source_{index}_must_be_valid_object")
        source_id = _safe_id(source.get("id"), f"source_{index}_id")
        if source_id in source_map:
            raise RelationError("duplicate_source_id")
        source_title = _required_text(source.get("title"), f"source_{source_id}_title")
        url = _required_text(source.get("url"), f"source_{source_id}_url", max_length=MAX_URL_CHARS)
        _validate_source_url(url, source_id)
        accessed_at = _required_text(source.get("accessed_at"), f"source_{source_id}_accessed_at")
        try:
            if not re.fullmatch(r"\d{4}-\d{2}-\d{2}", accessed_at):
                raise ValueError("date_format")
            date.fromisoformat(accessed_at)
        except ValueError as exc:
            raise RelationError(f"source_{source_id}_accessed_at_invalid") from exc
        source_type = source.get("source_type", "unspecified")
        license_name = source.get("license", "unspecified")
        if not isinstance(source_type, str) or len(source_type) > 256:
            raise RelationError(f"source_{source_id}_source_type_invalid")
        if not isinstance(license_name, str) or len(license_name) > 512:
            raise RelationError(f"source_{source_id}_license_invalid")
        source_map[source_id] = {
            "id": source_id,
            "title": source_title,
            "url": url,
            "accessed_at": accessed_at,
            "source_type": source_type.strip() or "unspecified",
            "license": license_name.strip() or "unspecified",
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
        if not isinstance(node, dict) or set(node) - NODE_FIELDS:
            raise RelationError(f"node_{index}_must_be_valid_object")
        node_id = _safe_id(node.get("id"), f"node_{index}_id")
        if node_id in node_map:
            raise RelationError("duplicate_node_id")
        properties = node.get("properties", {})
        if not isinstance(properties, dict):
            raise RelationError(f"node_{node_id}_properties_must_be_object")
        try:
            if len(json.dumps(properties, ensure_ascii=False, allow_nan=False).encode("utf-8")) > MAX_FIELD_CHARS * 4:
                raise RelationError(f"node_{node_id}_properties_too_large")
        except (TypeError, ValueError) as exc:
            raise RelationError(f"node_{node_id}_properties_invalid") from exc
        evidence = _validate_source_references(node.get("source_ids", []), source_map, f"node_{node_id}_source_reference", required=False)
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
        if not isinstance(edge, dict) or set(edge) - EDGE_FIELDS:
            raise RelationError(f"edge_{index}_must_be_valid_object")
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
        evidence = _validate_source_references(evidence, source_map, f"edge_{edge_id}_source_reference", required=True)
        confidence = edge.get("confidence")
        if confidence is not None:
            if isinstance(confidence, bool) or not isinstance(confidence, (int, float)) or not 0 <= confidence <= 1:
                raise RelationError(f"edge_{edge_id}_confidence_out_of_range")
        assertion_status = edge.get("assertion_status", "research_assertion")
        if not isinstance(assertion_status, str) or assertion_status not in ASSERTION_STATUSES:
            raise RelationError(f"edge_{edge_id}_assertion_status_invalid")
        normalized_edges.append({
            "id": edge_id,
            "source": source_node,
            "target": target_node,
            "relation": relation,
            "source_ids": sorted(set(evidence)),
            "confidence": confidence,
            "assertion_status": assertion_status,
        })

    return {
        "schema_version": "1.0",
        "graph_id": graph_id,
        "title": title,
        "domain": domain,
        "description": description,
        "data_classification": classification,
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
        "data_classification": data["data_classification"],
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
        f"**Classification:** {data['data_classification']}  ",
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
        "data_classification": data["data_classification"],
        "summary": summarize_graph(data),
        "files": sorted(entries, key=lambda item: item["path"]),
        "created_at": datetime.now(timezone.utc).isoformat(),
    }
    manifest_path = output / "ARTIFACT_MANIFEST.json"
    manifest_path.write_text(json.dumps(manifest, ensure_ascii=False, indent=2, sort_keys=True) + "\n", encoding="utf-8")
    return {"output_dir": str(output), "file_count": len(files), "manifest": str(manifest_path), "summary": manifest["summary"]}

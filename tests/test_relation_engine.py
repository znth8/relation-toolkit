import json
from pathlib import Path
import tempfile
import unittest

from relation_toolkit.engine import RelationError, build_graph_package, find_path, summarize_graph, validate_graph
from relation_toolkit.__main__ import _load_graph


def graph():
    return {
        "schema_version": "1.0",
        "graph_id": "graph-001",
        "title": "Example research graph",
        "domain": "research_methods",
        "description": "Synthetic graph used for unit tests.",
        "data_classification": "synthetic",
        "sources": [
            {"id": "S1", "title": "Source one", "url": "https://example.org/1", "accessed_at": "2026-12-30"},
            {"id": "S2", "title": "Source two", "url": "https://example.org/2", "accessed_at": "2026-12-30"},
        ],
        "nodes": [
            {"id": "N1", "type": "concept", "label": "Reproducibility", "source_ids": ["S1"]},
            {"id": "N2", "type": "practice", "label": "Version control", "source_ids": ["S2"]},
            {"id": "N3", "type": "outcome", "label": "Traceability", "source_ids": ["S1", "S2"]},
        ],
        "edges": [
            {"id": "E1", "source": "N1", "target": "N3", "relation": "supports", "source_ids": ["S1"], "confidence": 0.8},
            {"id": "E2", "source": "N2", "target": "N3", "relation": "supports", "source_ids": ["S2"]},
        ],
    }


class RelationToolkitTests(unittest.TestCase):
    def test_graph_validates_and_summarizes(self):
        normalized = validate_graph(graph())
        self.assertEqual(normalized["graph_id"], "graph-001")
        self.assertEqual(normalized["data_classification"], "synthetic")
        summary = summarize_graph(normalized)
        self.assertEqual(summary["node_count"], 3)
        self.assertEqual(summary["edge_count"], 2)
        self.assertEqual(summary["isolated_nodes"], [])

    def test_data_classification_is_required_and_bounded(self):
        value = graph()
        del value["data_classification"]
        with self.assertRaisesRegex(RelationError, "missing_required_fields"):
            validate_graph(value)
        value = graph()
        value["data_classification"] = "confidential"
        with self.assertRaisesRegex(RelationError, "public_or_synthetic"):
            validate_graph(value)

    def test_unknown_graph_fields_are_rejected(self):
        value = graph()
        value["unexpected"] = True
        with self.assertRaisesRegex(RelationError, "unknown_fields"):
            validate_graph(value)

    def test_sensitive_properties_are_rejected(self):
        value = graph()
        value["nodes"][0]["properties"] = {"access_token": "placeholder"}
        with self.assertRaisesRegex(RelationError, "sensitive_content"):
            validate_graph(value)

    def test_credential_patterns_are_rejected(self):
        value = graph()
        value["description"] = "token " + "ghp_" + ("A" * 24)
        with self.assertRaisesRegex(RelationError, "sensitive_content"):
            validate_graph(value)

    def test_unknown_edge_endpoint_is_rejected(self):
        data = graph()
        data["edges"][0]["target"] = "UNKNOWN"
        with self.assertRaisesRegex(RelationError, "unresolved_endpoint"):
            validate_graph(data)

    def test_unknown_evidence_source_is_rejected(self):
        data = graph()
        data["edges"][0]["source_ids"] = ["MISSING"]
        with self.assertRaisesRegex(RelationError, "source_reference_invalid"):
            validate_graph(data)

    def test_unhashable_evidence_values_fail_closed(self):
        for location in ("node", "edge"):
            data = graph()
            record = data["nodes"][0] if location == "node" else data["edges"][0]
            record["source_ids"] = [{}]
            with self.assertRaisesRegex(RelationError, "source_reference_invalid"):
                validate_graph(data)

    def test_invalid_confidence_is_rejected(self):
        data = graph()
        data["edges"][0]["confidence"] = 2
        with self.assertRaisesRegex(RelationError, "confidence_out_of_range"):
            validate_graph(data)

    def test_non_https_source_is_rejected(self):
        data = graph()
        data["sources"][0]["url"] = "http://example.org"
        with self.assertRaisesRegex(RelationError, "must_be_https"):
            validate_graph(data)

    def test_private_and_local_source_hosts_are_rejected(self):
        for url in ("https://127.0.0.1/private", "https://10.0.0.1/private", "https://localhost/private", "https://service.internal/data"):
            data = graph()
            data["sources"][0]["url"] = url
            with self.subTest(url=url), self.assertRaisesRegex(RelationError, "public_host"):
                validate_graph(data)

    def test_source_url_with_embedded_credentials_is_rejected(self):
        data = graph()
        data["sources"][0]["url"] = "https://user:secret@example.org/1"
        with self.assertRaisesRegex(RelationError, "must_be_https_public"):
            validate_graph(data)

    def test_unhashable_assertion_status_is_rejected(self):
        data = graph()
        data["edges"][0]["assertion_status"] = []
        with self.assertRaisesRegex(RelationError, "assertion_status_invalid"):
            validate_graph(data)

    def test_invalid_date_format_is_rejected(self):
        data = graph()
        data["sources"][0]["accessed_at"] = "20261230"
        with self.assertRaisesRegex(RelationError, "accessed_at_invalid"):
            validate_graph(data)

    def test_oversized_label_is_rejected(self):
        from relation_toolkit.engine import MAX_FIELD_CHARS
        data = graph()
        data["nodes"][0]["label"] = "x" * (MAX_FIELD_CHARS + 1)
        with self.assertRaisesRegex(RelationError, "label_too_long"):
            validate_graph(data)

    def test_edge_count_limit_is_enforced(self):
        from relation_toolkit.engine import MAX_EDGES
        data = graph()
        data["edges"] = [{}] * (MAX_EDGES + 1)
        with self.assertRaisesRegex(RelationError, "within_limits"):
            validate_graph(data)

    def test_shortest_directed_path_is_returned(self):
        data = graph()
        data["edges"].append({"id": "E3", "source": "N3", "target": "N2", "relation": "related_to", "source_ids": ["S1"]})
        self.assertEqual(find_path(data, "N1", "N2"), ["N1", "N3", "N2"])
        self.assertIsNone(find_path(data, "N2", "N1"))

    def test_builds_report_and_manifest_with_classification(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "package"
            result = build_graph_package(graph(), target)
            self.assertEqual(result["file_count"], 2)
            manifest = json.loads((target / "ARTIFACT_MANIFEST.json").read_text())
            self.assertEqual(manifest["artifact_type"], "research-knowledge-graph")
            self.assertEqual(manifest["data_classification"], "synthetic")
            report = (target / "knowledge-graph-report.md").read_text()
            self.assertIn("N1", report)
            self.assertIn("S1", report)
            self.assertIn("Classification:", report)

    def test_existing_output_is_never_overwritten(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "package"
            target.mkdir()
            with self.assertRaises(FileExistsError):
                build_graph_package(graph(), target)


    def test_duplicate_json_keys_are_rejected_by_cli_loader(self):
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "graph.json"
            path.write_text('{"schema_version":"1.0","schema_version":"1.0"}', encoding="utf-8")
            with self.assertRaisesRegex(ValueError, "duplicate_graph_json_key"):
                _load_graph(path)

    def test_symlinked_graph_input_is_rejected(self):
        with tempfile.TemporaryDirectory() as temp:
            target = Path(temp) / "target.json"
            target.write_text("{}", encoding="utf-8")
            link_path = Path(temp) / "graph.json"
            link_path.symlink_to(target)
            with self.assertRaisesRegex(ValueError, "graph_file_must_be_regular_file"):
                _load_graph(link_path)

    def test_oversized_graph_input_is_rejected(self):
        from relation_toolkit.engine import MAX_GRAPH_BYTES
        with tempfile.TemporaryDirectory() as temp:
            path = Path(temp) / "graph.json"
            path.write_bytes(b" " * (MAX_GRAPH_BYTES + 1))
            with self.assertRaisesRegex(ValueError, "graph_size_invalid"):
                _load_graph(path)


if __name__ == "__main__":
    unittest.main()

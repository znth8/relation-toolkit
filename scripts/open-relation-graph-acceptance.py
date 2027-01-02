from __future__ import annotations

import hashlib
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import zipfile


ROOT = Path(__file__).resolve().parents[1]
GRAPH_FIXTURE = ROOT / "examples" / "research-graph.example.json"


def digest_bytes(value: bytes) -> str:
    return hashlib.sha256(value).hexdigest()


def digest_file(path: Path) -> str:
    return digest_bytes(path.read_bytes())


def run_cli(*args: str, expected_code: int = 0):
    result = subprocess.run(
        [sys.executable, "-m", "relation_toolkit", *args],
        cwd=ROOT,
        text=True,
        capture_output=True,
        check=False,
        timeout=30,
    )
    if result.returncode != expected_code:
        raise AssertionError(
            f"Relation CLI exit mismatch: expected={expected_code} actual={result.returncode}; "
            f"stdout={result.stdout[-1500:]} stderr={result.stderr[-1500:]}"
        )
    return (json.loads(result.stdout) if expected_code == 0 else None), result


def main() -> None:
    graph = json.loads(GRAPH_FIXTURE.read_text(encoding="utf-8"))
    with tempfile.TemporaryDirectory(prefix="open-relation-acceptance-") as temp:
        base = Path(temp)
        graph_path = base / "graph.json"
        graph_path.write_text(json.dumps(graph, ensure_ascii=False, indent=2) + "\n", encoding="utf-8")
        output_dir = base / "package"

        validated, _ = run_cli("validate", str(graph_path))
        assert validated["valid"] is True
        assert validated["graph_id"] == graph["graph_id"]

        summary, _ = run_cli("summary", str(graph_path))
        assert summary["node_count"] == len(graph["nodes"])
        assert summary["edge_count"] == len(graph["edges"])
        assert summary["source_count"] == len(graph["sources"])

        path_result, _ = run_cli("path", str(graph_path), "N1", "N3")
        assert path_result["path"] == ["N1", "N3"]

        built, _ = run_cli("build", str(graph_path), "--output", str(output_dir))
        assert built["file_count"] == 2
        package_manifest_path = Path(built["manifest"])
        package_manifest = json.loads(package_manifest_path.read_text(encoding="utf-8"))
        assert package_manifest["graph_id"] == graph["graph_id"]
        assert package_manifest["data_classification"] == graph["data_classification"]
        assert len(package_manifest["files"]) == 2

        package_files = {}
        for record in package_manifest["files"]:
            file_path = output_dir / record["path"]
            data = file_path.read_bytes()
            assert len(data) == record["bytes"]
            assert digest_bytes(data) == record["sha256"]
            package_files[record["path"]] = data

        manifest_before = digest_file(package_manifest_path)
        _, overwrite = run_cli("build", str(graph_path), "--output", str(output_dir), expected_code=2)
        assert "output_directory_must_not_exist" in overwrite.stderr
        assert digest_file(package_manifest_path) == manifest_before

        bad_graph = json.loads(json.dumps(graph))
        bad_graph["edges"][0]["target"] = "UNKNOWN_NODE"
        bad_path = base / "invalid-graph.json"
        bad_path.write_text(json.dumps(bad_graph), encoding="utf-8")
        _, invalid = run_cli("validate", str(bad_path), expected_code=2)
        assert "unresolved_endpoint" in invalid.stderr

        evidence_dir = ROOT / "dist" / "open-relation-graph-acceptance"
        evidence_dir.mkdir(parents=True, exist_ok=True)
        package_zip = evidence_dir / "research-graph-package.zip"
        with zipfile.ZipFile(package_zip, "w", compression=zipfile.ZIP_DEFLATED) as archive:
            for name, data in sorted(package_files.items()):
                archive.writestr(name, data)
            archive.writestr("ARTIFACT_MANIFEST.json", package_manifest_path.read_bytes())

        with zipfile.ZipFile(package_zip, "r") as archive:
            names = sorted(archive.namelist())
            expected_names = sorted([*package_files, "ARTIFACT_MANIFEST.json"])
            assert names == expected_names
            for name, expected in package_files.items():
                assert archive.read(name) == expected
            embedded_manifest = json.loads(archive.read("ARTIFACT_MANIFEST.json"))
            assert embedded_manifest == package_manifest

        evidence = {
            "schema_version": 1,
            "evidence_type": "open-relation-graph-operational-acceptance",
            "repository": os.environ.get("GITHUB_REPOSITORY", "local"),
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "workflow": os.environ.get("GITHUB_WORKFLOW", "local"),
            "run_id": int(os.environ.get("GITHUB_RUN_ID", "0")),
            "graph_id": graph["graph_id"],
            "data_classification": graph["data_classification"],
            "validation_status": "valid",
            "summary": summary,
            "path_query": path_result,
            "source_urls_recorded_not_fetched": [item["url"] for item in graph["sources"]],
            "source_fetch_performed": False,
            "package_file_count": len(package_files),
            "package_files": [
                {"path": name, "size_bytes": len(data), "sha256": digest_bytes(data)}
                for name, data in sorted(package_files.items())
            ],
            "package_manifest_sha256": manifest_before,
            "package_zip_sha256": digest_file(package_zip),
            "zip_readback": "PASS",
            "invalid_endpoint_rejected": "PASS",
            "existing_package_overwrite_rejected": "PASS",
            "external_intake_enabled": False,
            "dispatch_enabled": False,
            "external_publication": False,
        }
        evidence_path = evidence_dir / "execution-evidence.json"
        evidence_path.write_text(
            json.dumps(evidence, ensure_ascii=False, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        files = []
        for path in (package_zip, evidence_path):
            data = path.read_bytes()
            files.append({"path": path.name, "size_bytes": len(data), "sha256": digest_bytes(data)})
        receipt_manifest = {
            "schema_version": 1,
            "artifact_type": "relation-graph-acceptance-evidence",
            "repository": os.environ.get("GITHUB_REPOSITORY", "local"),
            "commit": os.environ.get("GITHUB_SHA", "local"),
            "run_id": int(os.environ.get("GITHUB_RUN_ID", "0")),
            "files": files,
        }
        receipt_path = evidence_dir / "manifest.json"
        receipt_path.write_text(
            json.dumps(receipt_manifest, sort_keys=True, indent=2) + "\n",
            encoding="utf-8",
        )
        reread = json.loads(receipt_path.read_text(encoding="utf-8"))
        for record in reread["files"]:
            data = (evidence_dir / record["path"]).read_bytes()
            assert len(data) == record["size_bytes"]
            assert digest_bytes(data) == record["sha256"]

        print(json.dumps({
            "acceptance": "PASS",
            "graph_id": graph["graph_id"],
            "node_count": summary["node_count"],
            "edge_count": summary["edge_count"],
            "source_count": summary["source_count"],
            "path_query": path_result["path"],
            "package_zip_sha256": digest_file(package_zip),
            "zip_readback": "PASS",
            "invalid_endpoint_rejected": "PASS",
            "overwrite_rejected": "PASS",
            "evidence_manifest_readback": "PASS",
        }, sort_keys=True))


if __name__ == "__main__":
    main()

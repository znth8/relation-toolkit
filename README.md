# RELATION Release & Artifact Manifest Toolkit

Part of the public research ecosystem. Focus: knowledge graphs, ontologies, semantic relationships, metadata, provenance, and evidence traceability. Read [Research Specialization](RESEARCH_SPECIALIZATION.md) for details.

A small, offline Python toolkit for validating candidate release records and recording/verifying artifact integrity.

## Local engine

See [ZENITH_ENGINE.md](ZENITH_ENGINE.md). The repository-local task engine supports:
- `build_manifest`: build a candidate manifest with file size and SHA-256.
- `verify_manifest`: verify an expected SHA-256 against a local artifact.

Run the sample:
```bash
python -m zenith_engine.engine --task examples/build-manifest.json
python -m unittest discover -s tests -v
```

Outputs are written once under `artifacts/runs/`. Duplicate task IDs, symlinks, and paths outside the workspace are rejected.

## Knowledge-graph research

Relation Toolkit additionally owns the structured representation of research knowledge: entity records, semantic relations, source references, provenance, and evidence graphs. It does not own the original literature search or scientific experiment; it structures and validates evidence produced by those specialists.

```bash
python -m relation_toolkit validate examples/research-graph.example.json
python -m relation_toolkit summary examples/research-graph.example.json
python -m relation_toolkit path examples/research-graph.example.json N1 N3
python -m relation_toolkit build examples/research-graph.example.json --output ./graph-package
python -m unittest discover -s tests -v
```

The graph validator checks unique IDs, source references, relation endpoints, supported relation types, HTTPS source references, and confidence ranges. The package contains normalized graph data, a readable report, and a SHA-256 manifest. Inferred relations must remain labelled as inferred; a structurally valid graph does not prove that a relation is true.

## Artifact manifests and release boundaries

Create an artifact manifest from a file under the selected root:
```bash
python scripts/build_artifact_manifest.py --root . --artifact examples/artifacts/sample.txt --repository example-org/example-product --ref demo-commit --artifact-id sample-artifact-1
python scripts/verify_artifact_manifest.py --root . --manifest examples/artifacts/sample.txt.manifest.json
```

A manifest proves file integrity only; it does not prove approval, publication, delivery, ownership, or legal rights.

Generated release manifests remain candidates:
- `release_state` is `candidate`.
- `approval.status` is `not_requested`.
- `distribution.external_publication` is `false`.

This toolkit does not crawl source websites, prove that a relation is factually true, upload files, publish releases, store credentials, or perform external actions.

## License

No open-source license has been applied to this repository. Public visibility does not grant permission to reuse, modify or redistribute the code.

## Local release gate

`release_check` verifies a supplied artifact digest but never grants publication approval. It reports a candidate state and rejects mismatches. This is an offline integrity check, not a legal or release authorization.


## Public capability manifest

See [capability.json](capability.json) for declared local capabilities, evidence status, supported input/output classes, and the repository-local execution boundary. External task intake and cross-repository dispatch are not enabled.

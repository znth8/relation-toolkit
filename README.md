# RELATION Release & Artifact Manifest Toolkit

Part of the public research ecosystem. Focus: knowledge graphs, semantic relationships, metadata, provenance, and artifact integrity. Read [Research Specialization](RESEARCH_SPECIALIZATION.md) for details.

A small, offline Python toolkit for validating candidate release records and recording/verifying artifact integrity.

## Capabilities

- Validate a release manifest against a local JSON Schema contract.
- Build an artifact manifest with SHA-256, size, media type and source provenance.
- Verify an existing artifact against its manifest.
- Reject unsafe relative paths, symlinks, path traversal and attempts to mark a candidate as externally published.
- Run with Python's standard library only.

## Research engine

The development branch adds an offline knowledge-graph toolkit for validating entities, semantic relations, source references and provenance, then packaging a graph, report and SHA-256 manifest. See [Research Toolkit](RESEARCH_TOOLKIT.md).

## Quick start

```bash
python -m relation_toolkit validate examples/research-graph.example.json
python -m relation_toolkit summary examples/research-graph.example.json
python -m relation_toolkit path examples/research-graph.example.json N1 N3
python -m relation_toolkit build examples/research-graph.example.json --output ./graph-package
python -m unittest discover -s tests -v
```

The existing release-manifest utility and the new graph engine address related but distinct tasks: file-release integrity versus knowledge/evidence relationships.

Create an artifact manifest from a file under the selected root:

```bash
python scripts/build_artifact_manifest.py --root . --artifact examples/artifacts/sample.txt --repository example-org/example-product --ref demo-commit --artifact-id sample-artifact-1
python scripts/verify_artifact_manifest.py --root . --manifest examples/artifacts/sample.txt.manifest.json
```

A manifest is evidence about a file; it is not evidence of approval, publication, delivery, ownership, or legal rights.

## Distribution boundary

All generated release manifests remain candidates:
- `release_state` is `candidate`.
- `approval.status` is `not_requested`.
- `distribution.external_publication` is `false`.

This toolkit does not crawl source websites, prove that a relation is true, upload files, publish releases, store credentials, or perform external actions.

## License

No open-source license has been applied to this repository. Public visibility does not grant permission to reuse, modify or redistribute the code.

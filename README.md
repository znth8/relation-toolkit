# RELATION — Knowledge Graph and Artifact Integrity Toolkit

Relation Toolkit is a repository-local Python tool for structuring evidence into bounded research graphs and verifying local artifact integrity. It does not perform source discovery or scientific experiments.

## Knowledge-graph CLI

Requirements: Python 3.11 or newer.

~~~bash
python -m relation_toolkit validate examples/research-graph.example.json
python -m relation_toolkit summary examples/research-graph.example.json
python -m relation_toolkit path examples/research-graph.example.json N1 N3
python -m relation_toolkit build examples/research-graph.example.json --output ./graph-package
python -m unittest discover -s tests -v
~~~

Every graph must explicitly declare data classification as public or synthetic. The validator checks bounded graph size, unique IDs, known source references, relation endpoints, supported relations, confidence ranges, assertion labels, public HTTPS source hosts, and sensitive-field/credential patterns. Graph input files are size-limited, regular files only, and duplicate JSON keys or symlink inputs are rejected.

The package contains normalized graph data, a readable evidence report, a classification-bearing artifact manifest, and SHA-256 digests. Inferred relationships must remain labelled as inferred.

## Interpretation and evidence limits

This is an offline structure/provenance tool: source URLs are recorded but never fetched. It does not establish that a source is accurate, that a relation is true, that rights are granted, or that an artifact is approved for release. A confidence value is supplied metadata, not a calibrated probability.

## Artifact integrity

The separate repository-local task engine supports bounded build_manifest, verify_manifest, and release_check operations on files under its selected workspace:

~~~bash
python -m zenith_engine.engine --task examples/build-manifest.json
python -m unittest discover -s tests -v
~~~

Its release check verifies a digest only. Generated release manifests remain candidates, approval remains not requested, and external publication remains false. This local task engine does not provide cross-repository dispatch or archive upload.

## Execution and rights boundary

- All current operations are local and offline; there is no web crawler, external task intake, or remote dispatch.
- Inputs are expected to be public or synthetic and must be labelled accordingly.
- No credentials, private-source access, shared compute, paid services, or external publication are enabled.
- No open-source license has been applied. Public visibility does not grant permission to reuse, modify, or redistribute the code.

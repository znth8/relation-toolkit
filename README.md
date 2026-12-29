# RELATION Release & Artifact Manifest Toolkit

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

## Distribution boundary

Generated records remain candidates:
- `release_state` is `candidate`.
- `approval.status` is `not_requested`.
- `distribution.external_publication` is `false`.

A manifest proves file integrity only; it does not prove approval, publication, delivery, ownership, or legal rights. This toolkit does not upload files, contact channels, publish releases, store credentials, or perform external actions.

## License

No open-source license has been applied to this repository. Public visibility does not grant permission to reuse, modify or redistribute the code.

## Local release gate

`release_check` verifies a supplied artifact digest but never grants publication approval. It reports a candidate state and rejects mismatches. This is an offline integrity check, not a legal or release authorization.

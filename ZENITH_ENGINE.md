# Repository-local engine

RELATION now has a bounded Python 3.11+ local task engine under `zenith_engine/`. Its adapter handles local artifact integrity; it does not approve or publish releases.

## Supported tasks
- `build_manifest`: compute size and SHA-256 for a regular file inside the workspace and mark it as a candidate.
- `verify_manifest`: verify a supplied SHA-256 digest against a local artifact.

## Run
```bash
python -m zenith_engine.engine --task examples/build-manifest.json
python -m unittest discover -s tests -v
```

Task envelopes are versioned JSON. Outputs are written once under `artifacts/runs/`; duplicate task IDs fail closed. Symlinks and paths outside the workspace are rejected.

## Boundaries
No shell execution, network access, remote intake, credentials, cross-repository dispatch, external publication, or paid services. A manifest proves file integrity only, not approval, ownership, delivery, or legal rights. This document covers only local execution and excludes private architecture maps and internal routing data.
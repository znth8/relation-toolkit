"""RELATION-local artifact integrity handlers."""
import hashlib
from pathlib import Path

def _safe(path, root):
    p = (root / path).resolve()
    if root.resolve() not in p.parents or p.is_symlink() or not p.is_file():
        raise ValueError("artifact must be a regular file inside the workspace")
    return p

def build_manifest(inputs, root):
    p = _safe(inputs.get("path", ""), root)
    h = hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda: stream.read(1024 * 1024), b""):
            h.update(chunk)
    return {"artifact_path": str(p.relative_to(root.resolve())), "size_bytes": p.stat().st_size, "sha256": h.hexdigest(), "release_state": "candidate", "approval": {"status": "not_requested"}, "distribution": {"external_publication": False}}

def verify_manifest(inputs, root):
    expected = inputs.get("sha256")
    if not isinstance(expected, str) or len(expected) != 64:
        raise ValueError("sha256 must be a 64-character hex digest")
    actual = build_manifest(inputs, root)
    if actual["sha256"] != expected.lower():
        raise ValueError("artifact digest mismatch")
    return {"verified": True, **actual}

HANDLERS = {"build_manifest": build_manifest, "verify_manifest": verify_manifest}

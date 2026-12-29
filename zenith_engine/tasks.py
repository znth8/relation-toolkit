"""RELATION-local artifact integrity handlers."""
import hashlib, os, re
from pathlib import Path

def safe_file(value,root):
    raw=Path(os.path.abspath(root/value)); base=root.resolve()
    if raw!=base and base not in raw.parents: raise ValueError("path escapes workspace")
    for part in (raw,*raw.parents):
        if part.is_symlink(): raise ValueError("symlinks are not accepted")
        if part==base: break
    p=raw.resolve()
    if p!=base and base not in p.parents: raise ValueError("resolved path escapes workspace")
    if not p.is_file(): raise ValueError("expected a regular file")
    return p

def build_manifest(inputs,root):
    p=safe_file(inputs.get("path",""),root); h=hashlib.sha256()
    with p.open("rb") as stream:
        for chunk in iter(lambda:stream.read(1024*1024),b""): h.update(chunk)
    return {"artifact_path":str(p.relative_to(root.resolve())),"size_bytes":p.stat().st_size,"sha256":h.hexdigest(),"release_state":"candidate","approval":{"status":"not_requested"},"distribution":{"external_publication":False}}

def verify_manifest(inputs,root):
    expected=inputs.get("sha256")
    if not isinstance(expected,str) or not re.fullmatch(r"[0-9a-fA-F]{64}",expected): raise ValueError("sha256 must be a 64-character hex digest")
    actual=build_manifest(inputs,root)
    if actual["sha256"]!=expected.lower(): raise ValueError("artifact digest mismatch")
    return {"verified":True,**actual}
def release_check(inputs,root):
    """Check integrity against a supplied digest; never authorize publication."""
    verified=verify_manifest(inputs,root)
    return {"integrity_verified":True,"artifact_path":verified["artifact_path"],
            "sha256":verified["sha256"],"size_bytes":verified["size_bytes"],
            "release_state":"candidate","publication_allowed":False,
            "approval_status":"not_requested","external_publication":False,
            "reason":"Integrity alone does not establish approval or rights."}

HANDLERS={"build_manifest":build_manifest,"verify_manifest":verify_manifest,"release_check":release_check}

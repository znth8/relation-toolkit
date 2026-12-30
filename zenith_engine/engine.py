"""Bounded repository-local task engine: no shell, network, credentials, or remote dispatch."""
from __future__ import annotations
import argparse, hashlib, importlib.util, json, re, sys
from pathlib import Path
TASK_ID = re.compile(r"^[a-zA-Z0-9][a-zA-Z0-9._-]{0,63}$")

def _inside(root: Path, candidate: Path) -> Path:
    root = root.resolve()
    raw = candidate if candidate.is_absolute() else root / candidate
    raw = Path(__import__("os").path.abspath(raw))
    if raw != root and root not in raw.parents:
        raise ValueError("path escapes workspace")
    for part in (raw, *raw.parents):
        if part == root.parent: break
        if part.is_symlink(): raise ValueError("symlinks are not accepted")
        if part == root: break
    resolved = raw.resolve()
    if resolved != root and root not in resolved.parents:
        raise ValueError("resolved path escapes workspace")
    return resolved

def run_task(task_path: Path, workspace: Path) -> dict:
    root = workspace.resolve()
    task_file = _inside(root, task_path)
    task = json.loads(task_file.read_text(encoding="utf-8"))
    if not isinstance(task, dict) or task.get("schema_version") != 1: raise ValueError("unsupported task envelope")
    task_id, task_type = task.get("task_id"), task.get("task_type")
    if not isinstance(task_id, str) or not TASK_ID.fullmatch(task_id): raise ValueError("invalid task_id")
    if not isinstance(task_type, str) or not re.fullmatch(r"[a-z][a-z0-9_]{0,39}", task_type): raise ValueError("invalid task_type")
    inputs = task.get("inputs", {})
    if not isinstance(inputs, dict): raise ValueError("inputs must be an object")
    module_path = Path(__file__).with_name("tasks.py")
    spec = importlib.util.spec_from_file_location("repo_tasks", module_path)
    if spec is None or spec.loader is None: raise RuntimeError("task adapter unavailable")
    module = importlib.util.module_from_spec(spec); spec.loader.exec_module(module)
    handler = getattr(module, "HANDLERS", {}).get(task_type)
    if not callable(handler): raise ValueError("task_type is not enabled in this repository")
    result = handler(inputs, root)
    if not isinstance(result, dict): raise ValueError("task handler must return an object")
    output_dir = _inside(root, root / "artifacts" / "runs")
    output_dir.mkdir(parents=True, exist_ok=True)
    output = _inside(root, output_dir / f"{task_id}.json")
    if output.exists(): raise FileExistsError("run output already exists; use a new task_id")
    encoded = (json.dumps({"schema_version":1,"task_id":task_id,"task_type":task_type,"status":"completed","result":result},ensure_ascii=False,sort_keys=True,indent=2)+"\n").encode()
    output.write_bytes(encoded)
    return {"task_id":task_id,"status":"completed","output":str(output.relative_to(root)),"sha256":hashlib.sha256(encoded).hexdigest()}

def main() -> int:
    parser=argparse.ArgumentParser(description="Run one bounded local task")
    parser.add_argument("--task",required=True,type=Path); parser.add_argument("--workspace",default=".",type=Path)
    args=parser.parse_args()
    try: print(json.dumps(run_task(args.task,args.workspace),sort_keys=True)); return 0
    except Exception as exc: print(f"engine: {type(exc).__name__}: {exc}",file=sys.stderr); return 2
if __name__=="__main__": raise SystemExit(main())

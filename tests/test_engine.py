import json, tempfile, unittest
from pathlib import Path
from zenith_engine.engine import run_task
from zenith_engine import tasks

def sample_task(root, task_id="test-1"):
    (root/"sample.txt").write_text("sample artifact", encoding="utf-8")
    task_type=next(iter(tasks.HANDLERS))
    inputs={"path":"sample.txt"} if task_type in ("digest","build_manifest") else {"topic":"test topic"}
    path=root/"task.json"
    path.write_text(json.dumps({"schema_version":1,"task_id":task_id,"task_type":task_type,"inputs":inputs}),encoding="utf-8")
    return path

class EngineTests(unittest.TestCase):
    def test_runs_enabled_handler_and_writes_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); result=run_task(sample_task(root),root)
            self.assertEqual(result["status"],"completed")
            self.assertTrue((root/"artifacts/runs/test-1.json").is_file())
            self.assertEqual(len(result["sha256"]),64)
    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); outside=root.parent/"outside-task.json"; outside.write_text("{}")
            try:
                with self.assertRaises(ValueError): run_task(Path("../outside-task.json"),root)
            finally: outside.unlink(missing_ok=True)
    def test_rejects_duplicate_task_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); task=sample_task(root,"same")
            run_task(task,root)
            with self.assertRaises(FileExistsError): run_task(task,root)

class ReleaseTests(unittest.TestCase):
    def test_integrity_does_not_authorize_publication(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp)
            (root/"sample").write_bytes(b"public synthetic")
            digest=tasks.build_manifest({"path":"sample"},root)["sha256"]
            result=tasks.release_check({"path":"sample","sha256":digest},root)
            self.assertTrue(result["integrity_verified"])
            self.assertFalse(result["publication_allowed"])
            self.assertFalse(result["external_publication"])
            with self.assertRaises(ValueError):
                tasks.release_check({"path":"sample","sha256":"0"*64},root)

if __name__=="__main__": unittest.main()

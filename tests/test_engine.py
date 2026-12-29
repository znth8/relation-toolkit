import json, tempfile, unittest
from pathlib import Path
from engine import run_task

class EngineTests(unittest.TestCase):
    def test_runs_enabled_handler_and_writes_digest(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"tasks").mkdir()
            (root/"tasks"/"sample.json").write_text(json.dumps({"schema_version":1,"task_id":"test-1","task_type":"TASK","inputs":{}}))
            # The repository adapter is loaded beside this test's engine module.
            import tasks
            key=next(iter(tasks.HANDLERS))
            payload={"schema_version":1,"task_id":"test-1","task_type":key,"inputs":{}}
            (root/"tasks"/"sample.json").write_text(json.dumps(payload))
            result=run_task(Path("tasks/sample.json"), root)
            self.assertEqual(result["status"], "completed")
            self.assertTrue((root/"artifacts/runs/test-1.json").is_file())
    def test_rejects_path_traversal(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); outside=root.parent/"outside-task.json"
            outside.write_text("{}")
            try:
                with self.assertRaises(ValueError): run_task(Path("../outside-task.json"), root)
            finally:
                outside.unlink(missing_ok=True)
    def test_rejects_duplicate_task_id(self):
        with tempfile.TemporaryDirectory() as tmp:
            root=Path(tmp); (root/"task.json").write_text(json.dumps({"schema_version":1,"task_id":"same","task_type":"self_check","inputs":{}}))
            import tasks
            payload={"schema_version":1,"task_id":"same","task_type":next(iter(tasks.HANDLERS)),"inputs":{}}
            (root/"task.json").write_text(json.dumps(payload))
            run_task(Path("task.json"), root)
            with self.assertRaises(FileExistsError): run_task(Path("task.json"), root)

if __name__ == "__main__": unittest.main()

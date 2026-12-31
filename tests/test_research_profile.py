import json
import re
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PROFILE = ROOT / ".research" / "research-profile.json"


class ResearchProfileTests(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.profile = json.loads(PROFILE.read_text(encoding="utf-8"))

    def test_primary_domains_and_supporting_methods_are_unique(self):
        domains = self.profile["primary_domains"]
        methods = self.profile["supporting_methods"]
        self.assertTrue(domains)
        self.assertEqual(len(domains), len(set(domains)))
        self.assertTrue(all(re.fullmatch(r"[a-z][a-z0-9_]*", value) for value in domains))
        self.assertEqual(len(methods), len(set(methods)))

    def test_ownership_contract_has_owned_and_non_owned_work(self):
        contract = self.profile["ownership_contract"]
        self.assertTrue(contract["owns"])
        self.assertTrue(contract["does_not_own"])
        self.assertTrue(contract["collaboration_rule"])

    def test_artifact_production_is_shared(self):
        shared = self.profile["shared_capabilities"]
        self.assertIn("artifact_creation_and_packaging", shared)
        self.assertIn("sha256_integrity_manifest_generation", shared)
        self.assertNotIn("artifact_creation_and_packaging", self.profile["primary_domains"])

    def test_routing_does_not_claim_unconnected_integrations(self):
        rules = self.profile["routing_rules"]
        self.assertEqual(rules["primary_owner_selection"],
                         "research_task_method_and_deliverable_not_academic_subject_name")
        self.assertIn("no_shared_compute", rules["execution_boundary"])
        self.assertEqual(rules["factory_integration_status"],
                         "not_connected_or_runtime_verified")
        self.assertEqual(rules["kit_integration_status"],
                         "not_connected_or_runtime_verified")


if __name__ == "__main__":
    unittest.main()

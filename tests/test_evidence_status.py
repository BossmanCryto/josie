import importlib.util
import json
import os
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]


def load_module(name: str, relative_path: str):
    spec = importlib.util.spec_from_file_location(name, ROOT / relative_path)
    module = importlib.util.module_from_spec(spec)
    assert spec.loader is not None
    spec.loader.exec_module(module)
    return module


class EvidenceStatusTests(unittest.TestCase):
    def test_144_matrix_reports_not_tested_placeholder_slots(self):
        audit = load_module("josie_144_audit_matrix", "python/josie_144_audit_matrix.py")
        results = audit.perform_144_checks()
        statuses = [audit.status_for_result(status) for _, status in results]
        self.assertEqual(144, len(statuses))
        self.assertIn("NOT_TESTED", statuses)
        self.assertNotIn("PASSED", statuses)
        self.assertNotIn("FAILED", statuses)

    def test_144_matrix_uses_isolated_output_directory(self):
        audit = load_module("josie_144_audit_matrix_isolated", "python/josie_144_audit_matrix.py")
        with tempfile.TemporaryDirectory() as tmp:
            old = os.environ.get("JOSIE_AUDIT_OUTPUT")
            os.environ["JOSIE_AUDIT_OUTPUT"] = tmp
            audit.AUDIT_DIR = Path(tmp)
            audit.TARGET_JSON = audit.AUDIT_DIR / "josie_144_audit_matrix.json"
            try:
                matrix = audit.generate_matrix()
            finally:
                if old is None:
                    os.environ.pop("JOSIE_AUDIT_OUTPUT", None)
                else:
                    os.environ["JOSIE_AUDIT_OUTPUT"] = old
            self.assertEqual(144, matrix["total_checks_reported"])
            self.assertTrue((Path(tmp) / "josie_144_audit_matrix.json").is_file())

    def test_local_llm_is_marked_as_template_output(self):
        llm = load_module("omni_local_llm", "python/omni_local_llm.py")
        reasoning = llm.local_llm_reasoning({}, 2)
        self.assertEqual("deterministic_template", reasoning["inference_mode"])
        self.assertEqual("TEMPLATE_RESULT_NOT_LIVE_INFERENCE", reasoning["status"])
        self.assertIsNone(reasoning["confidence"])

    def test_firecrawl_bridge_only_writes_manifest(self):
        bridge = load_module("josie_firecrawl_bridge", "python/josie_firecrawl_bridge.py")
        with tempfile.TemporaryDirectory() as tmp:
            bridge.OUTPUT_DIR = Path(tmp)
            bridge.ignite_firecrawl()
            manifest = json.loads((Path(tmp) / "josie_firecrawl_manifest.json").read_text())
            self.assertFalse(manifest["research_requested"])
            self.assertEqual("MANIFEST_ONLY", manifest["status"])

    def test_self_improver_does_not_claim_code_changes(self):
        improver = load_module("omni_self_improver", "python/omni_self_improver.py")
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "omni_self_improver.py"
            script.write_text("test")
            improver.SELF_SCRIPT = script
            generation, size, note = improver.self_optimize_logic({"generation": 4})
            self.assertEqual(5, generation)
            self.assertEqual(4, size)
            self.assertIn("no code modification", note)


if __name__ == "__main__":
    unittest.main()

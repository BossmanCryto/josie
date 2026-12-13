import os
import sys
import tempfile
import unittest
import json
from pathlib import Path
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))

import josie_144_audit_matrix as audit
import josie_firecrawl_bridge as firecrawl
import omni_local_llm as local_llm
import omni_self_improver as self_improver


class EvidenceScriptTests(unittest.TestCase):
    def test_144_matrix_counts_real_statuses(self):
        checks = [
            ("pass", True),
            ("fail", False),
            ("skip", "SKIP"),
            ("untested", "NOT_TESTED"),
        ]
        statuses = [audit.normalize_status(status) for _, status in checks]
        self.assertEqual(["PASS", "FAIL", "SKIP", "NOT_TESTED"], statuses)

    def test_firecrawl_bridge_never_performs_network_request_without_live_call(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(firecrawl, "OUTPUT_DIR", Path(tmp)), patch.dict(
                os.environ,
                {"FIRECRAWL_API_KEY": "", "FIRECRAWL_TARGET_URL": ""},
                clear=True,
            ):
                firecrawl.ignite_firecrawl()
                manifest = json.loads((Path(tmp) / "josie_firecrawl_manifest.json").read_text())
        self.assertEqual("not_tested", manifest["status"])
        self.assertFalse(manifest["network_request_performed"])

    def test_local_llm_reports_not_available_instead_of_canned_inference(self):
        with tempfile.TemporaryDirectory() as tmp:
            with patch.object(local_llm, "CORE_ROOT", Path(tmp)):
                result = local_llm.local_llm_reasoning({}, 2)
        self.assertEqual("not_available", result["inference_mode"])
        self.assertIn("No local model", result["reasoning_output"])

    def test_self_improver_reports_measured_syntax_result(self):
        with tempfile.TemporaryDirectory() as tmp:
            script = Path(tmp) / "omni_self_improver.py"
            script.write_text("VALUE = 1\n")
            with patch.object(self_improver, "SELF_SCRIPT", script):
                _, size, note, compile_ok = self_improver.self_optimize_logic({"generation": 1})
        self.assertTrue(compile_ok)
        self.assertEqual(len("VALUE = 1\n"), size)
        self.assertIn("syntax check PASS", note)


if __name__ == "__main__":
    unittest.main()

"""Black-box checks for both JOSIE inventory commands in a disposable home."""
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch

ROOT = Path(__file__).resolve().parents[1]
SCRIPTS = ROOT / "python" if (ROOT / "python/omni_core.py").is_file() else ROOT
sys.path.insert(0, str(SCRIPTS))
import local_report


class LocalReports(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.utilities = self.home / "@Utilities"
        self.utilities.mkdir()
        self.ledger = self.home / "kernel_state.json"

    def command(self, script):
        return [sys.executable, str(SCRIPTS / (script + ".py"))]

    def env(self):
        return dict(os.environ, HOME=str(self.home), USERPROFILE=str(self.home))

    def invoke(self, script="omni_core", success=True):
        result = subprocess.run(self.command(script), cwd=self.home, env=self.env(),
                                capture_output=True, text=True, timeout=10)
        self.assertEqual(result.returncode, 0 if success else 1, result.stderr)
        if not success:
            self.assertIn("No report saved", result.stdout)
            self.assertNotIn("inventory saved", result.stdout)
            return
        self.assertIn("Gem sync: not attempted", result.stdout)
        self.assertIn("Model update: not attempted", result.stdout)
        return json.loads(self.ledger.read_text())["local_reports"][script]

    def test_zero_is_a_baseline_not_a_sync_or_training_run(self):
        for script in ("omni_core", "omni_max"):
            report = self.invoke(script)
            self.assertEqual(report["status"], "local_inventory_only")
            self.assertEqual(report["gem_sync"], "not_attempted")
            self.assertEqual(report["model_update"], "not_attempted")
            self.assertEqual(report["counts"]["utilities"], 0)
            self.assertIsNone(report["delta"]["utilities"])
            self.assertIn("P+D=H", report["historical_architecture"])
        state = json.loads(self.ledger.read_text())
        for key in ("learning_cycles", "optimizations", "target_gem", "architecture"):
            self.assertNotIn(key, state)

    def test_add_unchanged_remove_and_separate_baselines(self):
        self.invoke()
        entry = self.utilities / "private-name"
        entry.write_text("private-content")
        (self.utilities / "directory").mkdir()
        (self.home / "sample.py").touch()
        (self.home / "omni_max.py").touch()
        other = self.invoke("omni_max")
        self.assertEqual(other["counts"], {"utilities": 1, "python_files": 1})
        self.assertIsNone(other["delta"]["utilities"])
        self.assertEqual(self.invoke()["delta"]["utilities"], 1)
        self.assertEqual(self.invoke()["delta"]["utilities"], 0)
        entry.unlink()
        self.assertEqual(self.invoke()["delta"]["utilities"], -1)
        self.assertNotIn("private-", self.ledger.read_text())

    def test_fresh_install_creates_utilities(self):
        self.utilities.rmdir()
        self.assertEqual(self.invoke()["counts"]["utilities"], 0)
        self.assertTrue(self.utilities.is_dir())

    def test_missing_source_keeps_previous_report(self):
        self.invoke()
        previous = self.ledger.read_bytes()
        self.utilities.rmdir()
        self.invoke(success=False)
        self.assertEqual(previous, self.ledger.read_bytes())

    def test_broken_ledgers_are_preserved(self):
        for broken in ("{", "[]", '{"local_reports":false}'):
            self.ledger.write_text(broken)
            self.invoke("omni_max", success=False)
            self.assertEqual(broken, self.ledger.read_text())

    def test_retains_legacy_state(self):
        historical = {"architecture": "legacy", "execution_cycles": 9,
                      "learning_cycles": 4, "modules": {"example": {"status": "old"}}}
        self.ledger.write_text(json.dumps(historical))
        self.invoke()
        self.invoke("omni_max")
        current = json.loads(self.ledger.read_text())
        self.assertEqual(set(current.pop("local_reports")), {"omni_core", "omni_max"})
        self.assertEqual(historical, current)

    def test_failed_replace_keeps_previous_ledger(self):
        self.ledger.write_text("{}")
        before = set(self.home.iterdir())
        with patch.object(local_report.os, "replace", side_effect=PermissionError):
            with self.assertRaises(PermissionError):
                local_report.record(self.ledger, "omni_core", {"utilities": 0})
        self.assertEqual(set(self.home.iterdir()), before)
        self.assertEqual(self.ledger.read_text(), "{}")

    @unittest.skipUnless(os.name == "posix", "POSIX locking")
    def test_concurrent_commands_keep_both_results(self):
        processes = [subprocess.Popen(self.command(name), cwd=self.home, env=self.env(),
                                      stdout=subprocess.DEVNULL)
                     for name in ("omni_core", "omni_max")]
        for proc in processes:
            self.assertEqual(proc.wait(timeout=10), 0)
        reports = json.loads(self.ledger.read_text())["local_reports"]
        self.assertEqual(set(reports), {"omni_core", "omni_max"})

    @unittest.skipUnless(os.name == "posix", "symlink support")
    def test_linked_ledger_is_not_replaced(self):
        target = self.home / "other.json"
        target.write_text("{}")
        self.ledger.symlink_to(target)
        self.invoke(success=False)
        self.assertTrue(self.ledger.is_symlink())
        self.assertEqual(target.read_text(), "{}")


if __name__ == "__main__":
    unittest.main()

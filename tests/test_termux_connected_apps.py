import os
import subprocess
import tempfile
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
SCRIPT = ROOT / "scripts" / "termux_connected_apps.sh"


class TermuxInstallerTests(unittest.TestCase):
    def test_bash_syntax(self):
        result = subprocess.run(["bash", "-n", str(SCRIPT)], capture_output=True, text=True)
        self.assertEqual(result.returncode, 0, result.stderr)

    def test_status_is_read_only_and_hides_secret_values(self):
        with tempfile.TemporaryDirectory() as tmp:
            home = Path(tmp)
            env = os.environ.copy()
            env.update({
                "HOME": str(home),
                "XDG_CONFIG_HOME": str(home / ".config"),
                "JOSIE_CONNECTED_APPS_HOME": str(home / ".local"),
                "FIRECRAWL_API_KEY": "must-not-appear",
            })
            first = subprocess.run(["bash", str(SCRIPT), "status"], env=env, capture_output=True, text=True)
            second = subprocess.run(["bash", str(SCRIPT), "status"], env=env, capture_output=True, text=True)
            self.assertEqual(first.returncode, 0, first.stderr)
            self.assertEqual(second.returncode, 0, second.stderr)
            self.assertNotIn("must-not-appear", first.stdout + first.stderr)
            self.assertFalse((home / ".bashrc").exists())
            self.assertIn("Firecrawl:       yes", first.stdout)
            self.assertEqual(first.stdout, second.stdout)
            self.assertFalse((home / ".config" / "josie-connected-apps").exists())

    def test_config_is_never_executed(self):
        with tempfile.TemporaryDirectory() as tmp:
            path = Path(tmp) / "config.env"
            marker = Path(tmp) / "unexpected"
            path.write_text(f"ACADEMIC_EMAIL=$(touch {marker})\nFIRECRAWL_API_KEY=private-value\n")
            result = subprocess.run(["bash", str(SCRIPT), "status"], check=True,
                                    capture_output=True, text=True,
                                    env={"HOME": tmp, "PATH": os.environ["PATH"], "JOSIE_CONFIG": str(path)})
            self.assertFalse(marker.exists())
            self.assertNotIn("private-value", result.stdout + result.stderr)
            self.assertIn("Firecrawl:       yes", result.stdout)


if __name__ == "__main__":
    unittest.main()

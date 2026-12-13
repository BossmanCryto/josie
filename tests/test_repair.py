import contextlib
import io
import json
import os
from pathlib import Path
import subprocess
import sys
import tempfile
import unittest
from unittest.mock import patch
from urllib.error import HTTPError

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT / "python"))
import connected_apps_web as dashboard
import josie_144_audit_matrix as audit
import josie_config
import josie_runtime as runtime
import omni_local_llm as local
import omni_self_improver as ledger
import gemini_integration as gemini


class IsolatedCase(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.home = Path(tmp.name)
        self.env = {"PATH": os.environ["PATH"], "HOME": tmp.name, "PYTHONNOUSERSITE": "1"}
        self.replace(patch.dict(os.environ, self.env, clear=True))
        self.replace(patch.object(runtime, "STATE_FILE", self.home / "providers.json"))

    def replace(self, mock):
        self.addCleanup(mock.stop)
        return mock.start()


class ConnectorTests(IsolatedCase):
    def test_launchers_run_outside_checkout(self):
        for path in ("agi", "bin/agi"):
            output = subprocess.run([sys.executable, str(ROOT / path), "connectors", "status"],
                                    cwd=self.home, env=self.env, capture_output=True,
                                    text=True, timeout=12, check=True)
            self.assertIn("Provider access has not been tested", output.stdout)
        self.assertFalse((self.home / ".bashrc").exists())

    def test_shell_path_for_auth_and_start(self):
        for mode in ("auth", "start"):
            with patch.object(runtime, "run_program", return_value=0) as run:
                self.assertEqual(runtime.main(["connectors", mode]), 0)
                self.assertEqual(run.call_args[0][0], [
                    "bash", str(ROOT / "scripts/termux_connected_apps.sh"), mode])

    def test_scope_and_remote_matching(self):
        os.environ.update(GOOGLE_REFRESH_TOKEN="dummy",
                          GOOGLE_OAUTH_SCOPES="https://www.googleapis.com/auth/calendar.readonly notgmail")
        self.replace(patch.object(josie_config, "remote_names", return_value={"othergdrive:", "outlook:"}))
        flags = josie_config.local_status()
        self.assertTrue(flags["OneDrive"])
        self.assertFalse(flags["Outlook"])
        status = {a["name"]: a["status"] for a in dashboard.get_app_statuses()}
        self.assertEqual(status["Google Drive"], "setup_needed")
        self.assertEqual(status["Gmail"], "setup_needed")
        self.assertEqual(status["Google Calendar"], "configured")
        os.environ.pop("GOOGLE_REFRESH_TOKEN")
        self.assertFalse(josie_config.local_status()["Google Calendar"])

    def test_config_preserves_environment_and_ignores_shell_options(self):
        cfg = self.home / "config.env"
        cfg.write_text("PATH=/other\nGOOGLE_CLOUD_PROJECT=from-file\nJOSIE_MODEL='model 1'\n")
        os.environ["GOOGLE_CLOUD_PROJECT"] = "session"
        runtime.load_env_file(cfg)
        self.assertEqual(os.environ["GOOGLE_CLOUD_PROJECT"], "session")
        self.assertEqual(os.environ["JOSIE_MODEL"], "model 1")
        self.assertEqual(os.environ["PATH"], self.env["PATH"])

    def test_default_fallback_does_not_send_prompts_to_pollinations(self):
        with patch.object(runtime, "request") as request:
            os.environ["JOSIE_PROVIDER_ORDER"] = "pollinations"
            with self.assertRaisesRegex(runtime.ProviderError, "disabled"):
                runtime.ask("private")
            request.assert_not_called()

    def test_http_rate_limit_and_error_redaction(self):
        with patch("urllib.request.build_opener") as opener:
            opener.return_value.open.side_effect = HTTPError("url", 429, "private",
                                                             {"Retry-After": "91"}, None)
            with self.assertRaises(runtime.ProviderError) as err:
                runtime.request("https://example.invalid/", {"test": 1})
            self.assertEqual(err.exception.retry_after, 91)
            self.assertNotIn("private", str(err.exception))
            opener.assert_called_once_with(runtime.NoRedirect)

    def test_invalid_state_does_not_break_next_request(self):
        runtime.STATE_FILE.write_text('{"a":{"open_until":"x","failures":"x"}}')
        self.assertEqual(runtime.circuit_open("a"), 0)
        runtime.record_failure("a", runtime.ProviderError("offline", 20))
        self.assertGreater(runtime.circuit_open("a"), 0)
        self.assertLessEqual(runtime.circuit_open("a"), 20)

    def test_vertex_invalid_location_and_redacted_errors(self):
        os.environ.update(GOOGLE_CLOUD_PROJECT="p", GOOGLE_ACCESS_TOKEN="private",
                          GOOGLE_CLOUD_LOCATION="bad/path")
        with patch("urllib.request.build_opener") as opener:
            with self.assertRaises(gemini.GeminiError):
                gemini.request_reply("test")
            opener.assert_not_called()
            os.environ["GOOGLE_CLOUD_LOCATION"] = "global"
            opener.return_value.open.side_effect = HTTPError("url", 403, "private", {},
                                                             io.BytesIO(b"private"))
            with self.assertRaisesRegex(gemini.GeminiError, "HTTP 403") as err:
                gemini.request_reply("test")
            self.assertNotIn("private", str(err.exception))
            self.assertEqual(opener.return_value.open.call_args[0][0].host, "aiplatform.googleapis.com")


class EvidenceTests(IsolatedCase):
    def test_matrix_uses_real_slots_and_only_read_only_probes(self):
        for name in ("JSI_DIR", "AUDIT_DIR", "HOME", "PREFIX"):
            self.replace(patch.object(audit, name, self.home))
        self.replace(patch.object(audit, "run_rish", return_value=None))
        cmd = self.replace(patch.object(audit, "run_cmd", return_value=(False, "")))
        (self.home / "bad.py").write_text("if")
        (self.home / "ok.py").write_text("x = 1")
        rows = audit.perform_144_checks()
        report = audit.summarize(rows)
        self.assertEqual(len(rows), 144)
        self.assertEqual(rows[55][1], "FAIL")
        self.assertEqual(rows[56][1], "PASS")
        self.assertEqual(rows[57][1], "SKIP")
        self.assertEqual(rows[126][1], "NOT_TESTED")
        self.assertEqual(rows[142][1], "NOT_TESTED")
        self.assertEqual(rows[143][1], "PASS")
        self.assertEqual(report["total_checks_skipped"], 63)
        self.assertEqual(report["total_checks_executed"] + report["total_checks_not_tested"], 81)
        self.assertLess(report["coverage_percentage"], 100)
        for call in cmd.call_args_list:
            self.assertEqual(call[0][0][0], "git")

    def test_missing_slot_fails_integrity(self):
        self.assertEqual(audit.finalize([])[-1][1], "FAIL")

    def test_partial_coverage_never_reports_complete_success(self):
        report = audit.summarize([("a", "PASS"), ("b", "SKIP"), ("c", "NOT_TESTED")])
        self.assertEqual(report["system_status"], "INCOMPLETE")
        self.assertEqual(report["coverage_percentage"], 33.33)
        self.assertEqual(report["pass_rate_percentage"], 100)
        self.assertIsNone(audit.summarize([("a", "SKIP")])["pass_rate_percentage"])

    def test_ledger_handoff(self):
        path = self.home / "state.json"
        for module in (local, ledger):
            self.replace(patch.object(module, "LEDGER_FILE", path))
            self.replace(patch.object(module, "safe_run", return_value=""))
            with contextlib.redirect_stdout(io.StringIO()):
                module.main()
        state = json.loads(path.read_text())
        entry = next(iter(state["llm_evolution_log"].values()))
        self.assertFalse(entry["reasoning"]["model_invoked"])
        self.assertNotIn("confidence", entry["reasoning"])
        note = next(iter(state["evolution_history"].values()))
        self.assertFalse(note["improvement_measured"])
        self.assertGreater(note["script_size_bytes"], 0)
        self.assertEqual(path.stat().st_mode & 0o777, 0o600)

    def test_damaged_ledger_preserved(self):
        path = self.home / "state.json"
        path.write_text("damaged")
        self.replace(patch.object(ledger, "LEDGER_FILE", path))
        with self.assertRaises(ValueError):
            ledger.main()
        self.assertEqual(path.read_text(), "damaged")


class SmokeTests(IsolatedCase):
    def test_plain_text_asks_but_does_not_execute(self):
        with patch.object(runtime, "ask", return_value=("reply", "stub")) as ask:
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(runtime.main(["hello", "world"]), 0)
            self.assertEqual(ask.call_args[0][0], "hello world")
            with contextlib.redirect_stderr(io.StringIO()):
                self.assertEqual(runtime.main(["do", "anything"]), 2)
            ask.assert_called_once()

    def test_devcontainer_task(self):
        settings = json.loads((ROOT / ".devcontainer/devcontainer.json").read_text())
        self.assertEqual(settings["postCreateCommand"], "bash scripts/check_workspace.sh")
        subprocess.run(["bash", "-n", str(ROOT / "scripts/check_workspace.sh")], check=True)

    def test_default_status_cannot_claim_live_connections(self):
        out = io.StringIO()
        with contextlib.redirect_stdout(out):
            runtime.print_status()
        self.assertIn("untested", out.getvalue())
        self.assertIn("Provider access has not been tested", out.getvalue())
        self.assertNotIn("ready", out.getvalue())

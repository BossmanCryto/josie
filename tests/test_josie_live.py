import contextlib
import io
import json
import os
import sys
import tempfile
import unittest
from pathlib import Path
from unittest.mock import patch
from urllib.error import HTTPError

sys.path.insert(0, str(Path(__file__).resolve().parents[1] / "python"))
import josie_live as app


class LiveTests(unittest.TestCase):
    @patch("urllib.request.build_opener")
    def test_ask(self, opener):
        reply = {"status": "completed", "output": [{"type": "message", "content": [
            {"type": "output_text", "text": "OK"}]}]}
        opener.return_value.open.return_value = io.BytesIO(json.dumps(reply).encode())
        self.assertEqual(app.answer("test message", "dummy"), "OK")
        req = opener.return_value.open.call_args[0][0]
        self.assertEqual(req.full_url, "https://api.openai.com/v1/responses")
        self.assertFalse(json.loads(req.data)["store"])
        self.assertNotIn(b"dummy", req.data)
        opener.assert_called_once_with(app.NoRedirect)

    @patch("urllib.request.build_opener")
    def test_http_failure(self, opener):
        opener.return_value.open.side_effect = HTTPError("url", 403, "example-secret", {}, None)
        with self.assertRaisesRegex(app.Failure, "403") as result:
            app.check("OpenAI", "example-secret")
        self.assertNotIn("example-secret", str(result.exception))

    @patch.object(app, "request")
    def test_firecrawl(self, request):
        request.return_value = {"success": True, "data": {"web": [{"url": "https://example.org"}]}}
        self.assertIn("https://example.org", app.search("test", "dummy"))
        self.assertEqual(request.call_args[0][0], "https://api.firecrawl.dev/v2/search")
        request.return_value = {"success": False}
        with self.assertRaises(app.Failure):
            app.search("test", "dummy")

    @patch.object(app, "request")
    def test_checks_and_report(self, request):
        request.side_effect = [{"id": app.MODEL}, {"success": True, "data": {"remainingCredits": 1}}]
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {
            "HOME": home, "OPENAI_API_KEY": "dummy-openai", "FIRECRAWL_API_KEY": "dummy-fire"}):
            out = io.StringIO()
            with contextlib.redirect_stdout(out):
                self.assertEqual(app.run(["check", "--folder", home]), 0)
            report = next(Path(home).glob("*.json")).read_text()
            self.assertNotIn("dummy", report + out.getvalue())
            self.assertEqual(set(json.loads(report)["checks"]), {"OpenAI", "Firecrawl"})

    @patch("urllib.request.build_opener")
    def test_no_keys_no_calls(self, opener):
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"HOME": home}, clear=True):
            with contextlib.redirect_stdout(io.StringIO()):
                self.assertEqual(app.run(["check"]), 1)
        opener.assert_not_called()

    @patch.object(app, "rclone")
    def test_drive_readback_required(self, rc):
        rc.return_value = b"other"
        with tempfile.TemporaryDirectory() as home, patch.dict(os.environ, {"HOME": home}):
            with self.assertRaisesRegex(app.Failure, "readback"), contextlib.redirect_stdout(io.StringIO()):
                app.export_status({}, drive=True)
        self.assertEqual(rc.call_count, 2)

    @patch.object(app, "getpass")
    def test_no_fallback_echo(self, getpass):
        with patch.dict(os.environ, {}, clear=True), patch("sys.stdin.isatty", return_value=False):
            with self.assertRaises(app.Failure):
                app.credential("OpenAI", True)
        getpass.getpass.assert_not_called()

import contextlib
import io
import os
import unittest
from unittest.mock import patch
import josie_runtime as app


class AShellTests(unittest.TestCase):
    def test_fetch(self):
        with patch.object(app, "request", return_value=b"<title>Example</title>") as req, contextlib.redirect_stdout(io.StringIO()) as out:
            self.assertEqual(app.main(["fetch", "https://example.com"]), 0)
            req.assert_called_once_with("https://example.com")
            self.assertIn("Title: Example", out.getvalue())

    def test_quota(self):
        with patch.object(app, "ios_client", return_value=True), patch.dict(os.environ, {"FIRECRAWL_API_KEY": "dummy"}), patch.object(app, "json_request", side_effect=app.ProviderError("HTTP 402")) as req, contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(app.main(["scrape", "https://example.com"]), 1)
            req.assert_called_once()

    def test_native_cli(self):
        with patch.object(app, "ios_client", return_value=False), patch.object(app.shutil, "which", return_value="/bin/fc-search"), patch.object(app, "run_program", return_value=0) as run:
            self.assertEqual(app.main(["search", "example"]), 0)
            run.assert_called_once_with(["fc-search", "example"])

    def test_ios_shell(self):
        with patch.object(app, "ios_client", return_value=True), contextlib.redirect_stderr(io.StringIO()):
            self.assertEqual(app.main(["shell"]), 2)

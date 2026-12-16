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
            req.assert_called_once_with("https://example.com", follow_https=True)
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


    def test_interactive_command_not_sent_to_model(self):
        with patch("builtins.input", side_effect=[":fetch https://example.com", ":bogus", ":quit"]), patch.object(app, "request", return_value=b"<title>Example</title>"), patch.object(app, "ask") as ask, contextlib.redirect_stdout(io.StringIO()) as out, contextlib.redirect_stderr(io.StringIO()) as err:
            self.assertEqual(app.repl(""), 0)
            self.assertIn("Title: Example", out.getvalue())
            self.assertIn("Unknown session command", err.getvalue())
            ask.assert_not_called()

    def test_https_redirects_never_send_credentials(self):
        with self.assertRaises(app.ProviderError):
            app.request("https://example.com", headers={"Authorization": "test"}, follow_https=True)
        handler = app.HTTPSRedirect()
        with self.assertRaisesRegex(app.ProviderError, "unsafe redirect"):
            handler.redirect_request(None, None, 302, "", {}, "http://example.com")

    def test_openai_provider_is_explicit(self):
        from python import josie_live
        self.assertNotIn("openai", app.DEFAULT_ORDER.split(","))
        with patch.dict(os.environ, {"OPENAI_API_KEY": "test-key"}), patch.object(josie_live, "answer", return_value="response") as answer:
            self.assertEqual(app.openai_provider("question", "test-model"), "response")
            answer.assert_called_once_with("question", "test-key", model="test-model")

    def test_invalid_url_does_not_make_network_request(self):
        with patch.object(app, "request") as request, contextlib.redirect_stderr(io.StringIO()):
            for url in ("python3 agi repl", "https://python3 agi repl", "https://example.com:bad", "https://user:pass@example.com"):
                self.assertEqual(app.main(["fetch", url]), 1)
            request.assert_not_called()

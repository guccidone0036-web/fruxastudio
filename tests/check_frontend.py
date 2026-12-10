import pathlib
import re
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FrontendSafetyTests(unittest.TestCase):
    def test_inline_javascript_parses(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        scripts = re.findall(r"<script>(.*?)</script>", html, flags=re.S)
        self.assertTrue(scripts)
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as f:
            f.write("\n".join(scripts))
            name = f.name
        try:
            subprocess.run(["node", "--check", name], check=True, capture_output=True, text=True)
        finally:
            pathlib.Path(name).unlink(missing_ok=True)

    def test_legacy_password_and_provider_keys_are_not_in_frontend(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8").lower()
        for forbidden in ("fish audio key", "github token", 'type="password"', "localstorage.setitem"):
            self.assertNotIn(forbidden, html)

    def test_generation_is_explicitly_disabled(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="generate" class="primary" disabled', html)
        endpoint = (ROOT / "api" / "tts.py").read_text(encoding="utf-8")
        self.assertIn("generation_not_enabled", endpoint)
        self.assertNotIn("modal.Function", endpoint)

    def test_all_22_reference_voices_are_present(self):
        voices = (ROOT / "voices.js").read_text(encoding="utf-8")
        self.assertEqual(voices.count("file:"), 22)


if __name__ == "__main__":
    unittest.main()

import pathlib
import subprocess
import tempfile
import unittest

ROOT = pathlib.Path(__file__).resolve().parents[1]


class FrontendSafetyTests(unittest.TestCase):
    def test_external_frontend_javascript_parses(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('<script src="/app.js"></script>', html)
        self.assertNotIn("<script>", html)
        script = (ROOT / "app.js").read_text(encoding="utf-8")
        self.assertIn("fruxa_device_quota_id_v1", script)
        self.assertIn("const PLAN_SECONDS = {free:120,basic:3600,premium:8400};", script)
        self.assertIn("2 minutes lifetime per browser profile", (ROOT / "index.html").read_text(encoding="utf-8"))
        self.assertIn('id="ownerToggle"', html)
        self.assertIn('id="ownerPanel"', html)
        self.assertIn('fetch("/api/owner"', (ROOT / "app.js").read_text(encoding="utf-8"))
        script = (ROOT / "app.js").read_text(encoding="utf-8")
        with tempfile.NamedTemporaryFile("w", suffix=".js", encoding="utf-8", delete=False) as handle:
            handle.write(script)
            temp_path = pathlib.Path(handle.name)
        try:
            subprocess.run(["node", "--check", str(temp_path)], check=True, capture_output=True, text=True)
        finally:
            temp_path.unlink(missing_ok=True)

    def test_legacy_password_and_provider_keys_are_not_in_frontend(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8").lower()
        script = (ROOT / "app.js").read_text(encoding="utf-8").lower()
        combined = html + script
        for forbidden in ("fish audio key", "github token", 'type="password"', 'localstorage.setitem("script', "service_role_key"):
            self.assertNotIn(forbidden, combined)

    def test_generation_is_explicitly_disabled(self):
        html = (ROOT / "index.html").read_text(encoding="utf-8")
        self.assertIn('id="generate" class="primary" disabled', html)
        endpoint = (ROOT / "api" / "tts.py").read_text(encoding="utf-8")
        self.assertIn("generation_not_enabled", endpoint)
        self.assertNotIn("modal.Function", endpoint)

    def test_all_22_reference_voices_are_present(self):
        voices = (ROOT / "voices.js").read_text(encoding="utf-8")
        self.assertEqual(voices.count("file:"), 22)

    def test_env_template_contains_only_public_supabase_values(self):
        env = (ROOT / ".env.example").read_text(encoding="utf-8").lower()
        self.assertIn("supabase_url=", env)
        self.assertIn("supabase_anon_key=", env)
        self.assertIn("supabase_service_role_key=", env)
        self.assertNotIn("modal_token", env)
        frontend = (ROOT / "index.html").read_text(encoding="utf-8").lower() + (ROOT / "app.js").read_text(encoding="utf-8").lower()
        self.assertNotIn("supabase_service_role_key", frontend)

    def test_vercel_security_headers_exist(self):
        config = (ROOT / "vercel.json").read_text(encoding="utf-8")
        for header in ("Content-Security-Policy", "X-Content-Type-Options", "X-Frame-Options", "Referrer-Policy", "Strict-Transport-Security"):
            self.assertIn(header, config)


if __name__ == "__main__":
    unittest.main()

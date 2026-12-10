import json
import os
import unittest
from unittest.mock import patch

import fruxa_api_shared as shared


class ApiHelperTests(unittest.TestCase):
    def test_supabase_config_requires_https_and_both_values(self):
        with patch.dict(os.environ, {"SUPABASE_URL": "http://example.supabase.co", "SUPABASE_ANON_KEY": "public"}, clear=False):
            self.assertIsNone(shared.env_config())
        with patch.dict(os.environ, {"SUPABASE_URL": "https://example.supabase.co", "SUPABASE_ANON_KEY": "public"}, clear=False):
            self.assertEqual(shared.env_config(), ("https://example.supabase.co", "public"))

    def test_bearer_token_is_parsed_and_bounded(self):
        class Request:
            headers = {"Authorization": "Bearer abc123"}
        self.assertEqual(shared.bearer_token(Request()), "abc123")
        Request.headers = {"Authorization": "Basic abc123"}
        self.assertIsNone(shared.bearer_token(Request()))
        Request.headers = {"Authorization": "Bearer " + ("x" * 8193)}
        self.assertIsNone(shared.bearer_token(Request()))

    def test_google_identity_must_be_gmail(self):
        class Response:
            def __init__(self, payload):
                self.payload = payload
            def __enter__(self):
                return self
            def __exit__(self, *args):
                return False
            def read(self):
                return json.dumps(self.payload).encode()
        with patch("fruxa_api_shared.urllib.request.urlopen", return_value=Response({"id":"u1","email":"person@gmail.com","app_metadata":{"provider":"google"}})):
            self.assertEqual(shared.verify_user("https://example.supabase.co","anon","token"), {"id":"u1","email":"person@gmail.com"})
        with patch("fruxa_api_shared.urllib.request.urlopen", return_value=Response({"id":"u1","email":"person@workspace.example","app_metadata":{"provider":"google"}})):
            self.assertIsNone(shared.verify_user("https://example.supabase.co","anon","token"))
        with patch("fruxa_api_shared.urllib.request.urlopen", return_value=Response({"id":"u1","email":"person@gmail.com","app_metadata":{"provider":"email"}})):
            self.assertIsNone(shared.verify_user("https://example.supabase.co","anon","token"))

    def test_device_id_is_hashed_and_validated(self):
        class Request:
            headers = {"X-Fruxa-Device-Id":"123e4567-e89b-42d3-a456-426614174000"}
        value = shared.device_hash(Request())
        self.assertEqual(len(value), 64)
        Request.headers = {"X-Fruxa-Device-Id":"not-a-device-id"}
        self.assertIsNone(shared.device_hash(Request()))

    def test_admin_config_requires_service_role_key(self):
        with patch.dict(os.environ, {"SUPABASE_URL":"https://example.supabase.co","SUPABASE_ANON_KEY":"anon","SUPABASE_SERVICE_ROLE_KEY":"service"}, clear=False):
            self.assertEqual(shared.admin_config(), ("https://example.supabase.co","service"))
        with patch.dict(os.environ, {"SUPABASE_URL":"https://example.supabase.co","SUPABASE_ANON_KEY":"anon","SUPABASE_SERVICE_ROLE_KEY":""}, clear=False):
            self.assertIsNone(shared.admin_config())

    def test_rest_select_has_table_allowlist(self):
        with self.assertRaises(ValueError):
            shared.rest_select("https://example.supabase.co","anon","token","auth.users",{})


if __name__ == "__main__":
    unittest.main()

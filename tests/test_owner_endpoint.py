import io
import unittest
from unittest.mock import patch

from api import owner


class FakeRequest:
    def __init__(self, payload=b"", headers=None):
        self.headers = headers or {"Content-Length": str(len(payload))}
        self.rfile = io.BytesIO(payload)


class OwnerEndpointTests(unittest.TestCase):
    def test_non_owner_google_user_is_forbidden(self):
        request = FakeRequest(headers={"Authorization": "Bearer user-token"})
        with patch("api.owner.env_config", return_value=("https://example.supabase.co", "anon")), \
             patch("api.owner.bearer_token", return_value="user-token"), \
             patch("api.owner.admin_config", return_value=("https://example.supabase.co", "service")), \
             patch("api.owner.os.environ", {"FRUXA_OWNER_EMAIL": "owner@gmail.com"}), \
             patch("api.owner.verify_user", return_value={"id": "u1", "email": "other@gmail.com"}), \
             patch("api.owner.send_json") as send:
            result = owner.handler._owner(request)
        self.assertIsNone(result)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], 403)

    def test_invalid_action_payload_cannot_change_compute_switch(self):
        request = FakeRequest(b'{"action":"enable","extra":true}')
        with patch.object(owner.handler, "_owner", return_value=("https://example.supabase.co", "service")), \
             patch("api.owner.send_json") as send, \
             patch("api.owner.rest_admin_patch") as patch_budget, \
             patch("api.owner.rest_admin_upsert") as upsert_budget:
            owner.handler.do_POST(request)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], 400)
        patch_budget.assert_not_called()
        upsert_budget.assert_not_called()

    def test_automatic_pause_cannot_be_overridden_by_manual_enable(self):
        request = FakeRequest(b'{"action":"enable"}')
        with patch.object(owner.handler, "_owner", return_value=("https://example.supabase.co", "service")), \
             patch("api.owner.rest_admin_select", return_value=[{"manual_enabled": False, "paused": True}]), \
             patch("api.owner.send_json") as send, \
             patch("api.owner.rest_admin_patch") as patch_budget:
            owner.handler.do_POST(request)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], 409)
        patch_budget.assert_not_called()


if __name__ == "__main__":
    unittest.main()

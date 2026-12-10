import unittest
from unittest.mock import patch

from api import tts


class NoReadStream:
    def read(self, *args, **kwargs):
        raise AssertionError("Disabled endpoint must not read or accept a script body")


class FakeHandler:
    rfile = NoReadStream()


class TtsFailClosedTests(unittest.TestCase):
    def test_post_is_disabled_without_reading_or_forwarding_script(self):
        request = FakeHandler()
        with patch("api.tts.send_json") as send:
            tts.handler.do_POST(request)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], 503)
        payload = send.call_args.args[2]
        self.assertEqual(payload["code"], "generation_not_enabled")

    def test_get_reports_disabled(self):
        request = FakeHandler()
        with patch("api.tts.send_json") as send:
            tts.handler.do_GET(request)
        send.assert_called_once()
        self.assertEqual(send.call_args.args[1], 503)
        self.assertEqual(send.call_args.args[2]["code"], "generation_not_enabled")


if __name__ == "__main__":
    unittest.main()

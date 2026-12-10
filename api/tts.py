"""Fail-closed voice generation endpoint.

This endpoint intentionally does not accept scripts or forward requests to Modal.
The current Modal Function request-retention behavior has not been reconciled with
Fruxa's script-privacy requirement. Enable only after a reviewed privacy-safe design,
authenticated job reservation, provider billing guard, and private audio delivery exist.
"""
from http.server import BaseHTTPRequestHandler
from fruxa_api_shared import send_json


class handler(BaseHTTPRequestHandler):
    def do_POST(self):
        send_json(self, 503, {
            "error": "Voice generation temporarily disabled until privacy and billing safeguards are verified.",
            "code": "generation_not_enabled",
        })

    def do_GET(self):
        send_json(self, 503, {"status": "disabled", "code": "generation_not_enabled"})

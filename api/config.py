from http.server import BaseHTTPRequestHandler
from fruxa_api_shared import env_config, send_json


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        config = env_config()
        if not config:
            return send_json(self, 503, {"error": "Google login setup pending hai. Server environment variables configure nahi hain."})
        base_url, anon_key = config
        send_json(self, 200, {"supabaseUrl": base_url, "supabaseAnonKey": anon_key})

    def do_POST(self):
        send_json(self, 405, {"error": "Method not allowed"})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, OPTIONS")
        self.end_headers()

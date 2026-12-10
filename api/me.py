from datetime import datetime, timezone
from http.server import BaseHTTPRequestHandler
from fruxa_api_shared import bearer_token, env_config, rest_select, send_json, verify_user


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        config = env_config()
        token = bearer_token(self)
        if not config or not token:
            return send_json(self, 401, {"error": "Sign in required"})
        base_url, anon_key = config
        user = verify_user(base_url, anon_key, token)
        if not user:
            return send_json(self, 401, {"error": "Valid Gmail sign-in required"})

        month_start = datetime.now(timezone.utc).date().replace(day=1).isoformat()
        try:
            profiles = rest_select(
                base_url, anon_key, token, "profiles",
                {"select": "plan,free_seconds_used", "user_id": "eq." + user["id"], "limit": "1"},
            )
            if not profiles:
                return send_json(self, 503, {"error": "Database migration abhi apply nahi hui hai."})
            profile = profiles[0]
            plan = profile.get("plan", "free")
            if plan not in ("free", "basic", "premium"):
                return send_json(self, 503, {"error": "Account plan configuration invalid hai."})
            if plan == "free":
                used = int(profile.get("free_seconds_used") or 0)
            else:
                rows = rest_select(
                    base_url, anon_key, token, "monthly_usage",
                    {"select": "generated_seconds", "user_id": "eq." + user["id"], "month_start": "eq." + month_start, "limit": "1"},
                )
                used = int(rows[0].get("generated_seconds", 0)) if rows else 0
            return send_json(self, 200, {"plan": plan, "used_seconds": max(0, used)})
        except Exception:
            return send_json(self, 503, {"error": "Usage abhi load nahi ho paaya. Database setup aur RLS policies check karein."})

    def do_POST(self):
        send_json(self, 405, {"error": "Method not allowed"})

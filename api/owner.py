from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
import os

from fruxa_api_shared import admin_config, bearer_token, send_json, rest_admin_select, verify_user, env_config


def mask_email(value):
    value = str(value or "")
    local, sep, domain = value.partition("@")
    if not sep or not local:
        return "Gmail unavailable"
    return local[:1] + "***@" + domain


class handler(BaseHTTPRequestHandler):
    def do_GET(self):
        config = env_config()
        token = bearer_token(self)
        admin = admin_config()
        owner_email = os.environ.get("FRUXA_OWNER_EMAIL", "").strip().lower()
        if not config or not token:
            return send_json(self, 401, {"error": "Owner sign-in required"})
        if not admin or not owner_email:
            return send_json(self, 503, {"error": "Owner dashboard setup pending hai."})
        user = verify_user(config[0], config[1], token)
        if not user:
            return send_json(self, 401, {"error": "Valid Gmail sign-in required"})
        if user["email"] != owner_email:
            return send_json(self, 403, {"error": "Owner access nahi hai."})
        try:
            base_url, service_key = admin
            profiles = rest_admin_select(
                base_url, service_key, "profiles",
                {"select": "user_id,email,plan,created_at,last_seen_at", "order": "created_at.desc"},
            )
            usage_rows = rest_admin_select(
                base_url, service_key, "generation_jobs",
                {"select": "user_id,actual_audio_seconds,status", "status": "eq.succeeded"},
            )
            totals = {}
            for row in usage_rows:
                uid = row.get("user_id")
                totals[uid] = totals.get(uid, 0) + int(row.get("actual_audio_seconds") or 0)
            cutoff = datetime.now(timezone.utc) - timedelta(days=30)
            users = []
            total_seconds = 0
            active = 0
            for profile in profiles:
                seconds = totals.get(profile.get("user_id"), 0)
                total_seconds += seconds
                last_seen = profile.get("last_seen_at")
                is_active = False
                if last_seen:
                    try:
                        is_active = datetime.fromisoformat(last_seen.replace("Z", "+00:00")) >= cutoff
                    except (TypeError, ValueError):
                        pass
                if is_active:
                    active += 1
                users.append({
                    "email": mask_email(profile.get("email")),
                    "plan": profile.get("plan") or "free",
                    "created_at": profile.get("created_at"),
                    "last_seen_at": last_seen,
                    "generated_seconds": seconds,
                })
            return send_json(self, 200, {
                "total_users": len(profiles),
                "active_users_30d": active,
                "generated_seconds": total_seconds,
                "generated_hours": round(total_seconds / 3600, 2),
                "users": users,
            })
        except Exception:
            return send_json(self, 503, {"error": "Owner stats load nahi ho paaye. Database setup check karein."})

    def do_POST(self):
        return send_json(self, 405, {"error": "Method not allowed"})

from datetime import datetime, timedelta, timezone
from http.server import BaseHTTPRequestHandler
import json
import os

from fruxa_api_shared import (
    admin_config, bearer_token, send_json, rest_admin_select,
    rest_admin_patch, rest_admin_upsert, verify_user, env_config,
)


def mask_email(value):
    value = str(value or "")
    local, sep, domain = value.partition("@")
    if not sep or not local:
        return "Gmail unavailable"
    return local[:1] + "***@" + domain


def _month_start():
    return datetime.now(timezone.utc).date().replace(day=1).isoformat()


class handler(BaseHTTPRequestHandler):
    def _owner(self):
        config = env_config()
        token = bearer_token(self)
        admin = admin_config()
        owner_email = os.environ.get("FRUXA_OWNER_EMAIL", "").strip().lower()
        if not config or not token:
            send_json(self, 401, {"error": "Owner sign-in required"})
            return None
        if not admin or not owner_email:
            send_json(self, 503, {"error": "Owner dashboard setup pending hai."})
            return None
        user = verify_user(config[0], config[1], token)
        if not user:
            send_json(self, 401, {"error": "Valid Google Gmail sign-in required"})
            return None
        if user["email"] != owner_email:
            send_json(self, 403, {"error": "Owner access nahi hai."})
            return None
        return admin

    def do_GET(self):
        admin = self._owner()
        if not admin:
            return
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
            budget_rows = rest_admin_select(
                base_url, service_key, "compute_budget",
                {"select": "manual_enabled,paused,billing_pause_reason", "month_start": "eq." + _month_start(), "limit": "1"},
            )
            budget = budget_rows[0] if budget_rows else {}
            totals = {}
            for row in usage_rows:
                uid = row.get("user_id")
                totals[uid] = totals.get(uid, 0) + int(row.get("actual_audio_seconds") or 0)
            cutoff = datetime.now(timezone.utc) - timedelta(days=30)
            users, total_seconds, active = [], 0, 0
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
                "compute": {
                    "enabled": budget.get("manual_enabled") is True and budget.get("paused") is False,
                    "manual_enabled": budget.get("manual_enabled") is True,
                    "budget_paused": budget.get("paused") is True,
                    "pause_reason": budget.get("billing_pause_reason"),
                },
            })
        except Exception:
            return send_json(self, 503, {"error": "Owner stats load nahi ho paaye. Database migration/setup check karein."})

    def do_POST(self):
        admin = self._owner()
        if not admin:
            return
        try:
            length = int(self.headers.get("Content-Length", "0"))
        except ValueError:
            return send_json(self, 400, {"error": "Invalid request"})
        if length < 1 or length > 1024:
            return send_json(self, 400, {"error": "Invalid request"})
        try:
            payload = json.loads(self.rfile.read(length).decode("utf-8"))
        except (UnicodeDecodeError, json.JSONDecodeError):
            return send_json(self, 400, {"error": "Invalid JSON"})
        if not isinstance(payload, dict) or set(payload) != {"action"} or payload.get("action") not in {"enable", "disable"}:
            return send_json(self, 400, {"error": "Action must be enable or disable"})
        try:
            base_url, service_key = admin
            month = _month_start()
            rows = rest_admin_select(
                base_url, service_key, "compute_budget",
                {"select": "manual_enabled,paused", "month_start": "eq." + month, "limit": "1"},
            )
            if payload["action"] == "enable":
                if not rows:
                    rest_admin_upsert(base_url, service_key, "compute_budget", {
                        "month_start": month, "cap_usd": 25, "used_usd": 0,
                        "reserved_usd": 0, "paused": False, "manual_enabled": False,
                    })
                    rows = rest_admin_select(
                        base_url, service_key, "compute_budget",
                        {"select": "manual_enabled,paused", "month_start": "eq." + month, "limit": "1"},
                    )
                if not rows or rows[0].get("paused") is not False:
                    return send_json(self, 409, {"error": "Automatic billing pause is active. Manual ON cannot bypass it."})
                rest_admin_patch(
                    base_url, service_key, "compute_budget",
                    {"month_start": "eq." + month},
                    {"manual_enabled": True, "updated_at": datetime.now(timezone.utc).isoformat()},
                )
                return send_json(self, 200, {"ok": True, "enabled": True, "message": "Manual compute switch ON. Billing guard remains active."})
            if not rows:
                rest_admin_upsert(base_url, service_key, "compute_budget", {
                    "month_start": month, "cap_usd": 25, "used_usd": 0,
                    "reserved_usd": 0, "paused": False, "manual_enabled": False,
                })
            else:
                rest_admin_patch(
                    base_url, service_key, "compute_budget",
                    {"month_start": "eq." + month},
                    {"manual_enabled": False, "updated_at": datetime.now(timezone.utc).isoformat()},
                )
            return send_json(self, 200, {"ok": True, "enabled": False, "message": "Manual compute switch OFF."})
        except Exception:
            return send_json(self, 503, {"error": "Compute switch update failed. Database migration/setup check karein."})

    def do_OPTIONS(self):
        self.send_response(204)
        self.send_header("Allow", "GET, POST, OPTIONS")
        self.send_header("Cache-Control", "no-store")
        self.end_headers()

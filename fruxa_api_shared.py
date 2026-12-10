import hashlib
import json
import re
import os
import urllib.error
import urllib.parse
import urllib.request


def send_json(handler, status, payload):
    body = json.dumps(payload, ensure_ascii=False).encode("utf-8")
    handler.send_response(status)
    handler.send_header("Content-Type", "application/json; charset=utf-8")
    handler.send_header("Cache-Control", "no-store")
    handler.send_header("X-Content-Type-Options", "nosniff")
    handler.send_header("Content-Length", str(len(body)))
    handler.end_headers()
    handler.wfile.write(body)


def env_config():
    url = os.environ.get("SUPABASE_URL", "").rstrip("/")
    anon = os.environ.get("SUPABASE_ANON_KEY", "")
    if not url.startswith("https://") or not anon or len(anon) > 4096:
        return None
    return url, anon


def bearer_token(handler):
    value = handler.headers.get("Authorization", "")
    scheme, _, token = value.partition(" ")
    token = token.strip()
    if scheme.lower() != "bearer" or not token or len(token) > 8192:
        return None
    return token


def verify_user(base_url, anon_key, token):
    request = urllib.request.Request(
        base_url + "/auth/v1/user",
        headers={"apikey": anon_key, "Authorization": "Bearer " + token},
        method="GET",
    )
    try:
        with urllib.request.urlopen(request, timeout=8) as response:
            user = json.loads(response.read().decode("utf-8"))
    except (urllib.error.HTTPError, urllib.error.URLError, TimeoutError, ValueError):
        return None
    if not isinstance(user, dict) or not user.get("id"):
        return None
    email = str(user.get("email", "")).lower()
    app_metadata = user.get("app_metadata") or {}
    providers = app_metadata.get("providers") or []
    provider = app_metadata.get("provider")
    if not email.endswith("@gmail.com") or (provider != "google" and "google" not in providers):
        return None
    return {"id": user["id"], "email": email}


def rest_select(base_url, anon_key, token, table, query):
    if table not in {"profiles", "monthly_usage"}:
        raise ValueError("Unsupported table")
    url = base_url + "/rest/v1/" + table + "?" + urllib.parse.urlencode(query)
    request = urllib.request.Request(
        url,
        headers={
            "apikey": anon_key,
            "Authorization": "Bearer " + token,
            "Accept": "application/json",
        },
        method="GET",
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        data = json.loads(response.read().decode("utf-8"))
    if not isinstance(data, list):
        raise ValueError("Unexpected database response")
    return data

def device_hash(handler):
    raw = handler.headers.get("X-Fruxa-Device-Id", "").strip().lower()
    if not re.fullmatch(r"[0-9a-f]{8}-[0-9a-f]{4}-4[0-9a-f]{3}-[89ab][0-9a-f]{3}-[0-9a-f]{12}", raw):
        return None
    return hashlib.sha256(raw.encode("ascii")).hexdigest()


def rest_rpc(base_url, anon_key, token, function, payload):
    if function != "claim_fruxa_device":
        raise ValueError("Unsupported RPC")
    request = urllib.request.Request(
        base_url + "/rest/v1/rpc/" + function,
        data=json.dumps(payload).encode("utf-8"),
        headers={
            "apikey": anon_key,
            "Authorization": "Bearer " + token,
            "Content-Type": "application/json",
            "Accept": "application/json",
        },
        method="POST",
    )
    with urllib.request.urlopen(request, timeout=8) as response:
        return json.loads(response.read().decode("utf-8"))

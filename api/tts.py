from http.server import BaseHTTPRequestHandler
import base64, json, urllib.request, urllib.error

class handler(BaseHTTPRequestHandler):
    def do_OPTIONS(self):
        self.send_response(200)
        self.send_header("Access-Control-Allow-Origin", "*")
        self.send_header("Access-Control-Allow-Methods", "POST, OPTIONS")
        self.send_header("Access-Control-Allow-Headers", "Content-Type")
        self.end_headers()

    def do_POST(self):
        length = int(self.headers.get("Content-Length", 0))
        body = json.loads(self.rfile.read(length).decode("utf-8"))
        key = body.get("key", "").strip()
        text = body.get("text", "")
        ref_url = body.get("ref_url", "")
        ref_b64 = body.get("ref_b64", "")
        err_msg = ""
        try:
            if not key:
                raise Exception("API Key missing! Owner panel mein Fish API key dalein.")
            raw_bytes = b""
            if ref_b64:
                raw_bytes = base64.b64decode(ref_b64.split(",", 1)[-1])
            elif ref_url:
                req_u = urllib.request.Request(ref_url, headers={"User-Agent": "Mozilla/5.0"})
                raw_bytes = urllib.request.urlopen(req_u, timeout=15).read()

            if raw_bytes and len(raw_bytes) < 65000:
                raw_bytes = raw_bytes * 3

            raw_b64 = base64.b64encode(raw_bytes).decode("ascii") if raw_bytes else ""

            payload_obj = {
                "text": text,
                "format": "mp3"
            }
            if raw_b64:
                payload_obj["references"] = [{"audio": raw_b64, "text": "नमस्ते दोस्तों यह मेरी असली आवाज़ है"}]

            data = json.dumps(payload_obj).encode("utf-8")
            api_endpoint = "https://" + ".".join(["api", "fish", "audio"]) + "/v1/tts"
            for mdl in ["s1", "s3-pro", "speech-1.6"]:
                try:
                    req = urllib.request.Request(api_endpoint, data=data, method="POST")
                    req.add_header("Authorization", f"Bearer {key}")
                    req.add_header("Content-Type", "application/json")
                    req.add_header("model", mdl)
                    audio = urllib.request.urlopen(req, timeout=45).read()
                    if len(audio) > 500:
                        self.send_response(200)
                        self.send_header("Content-Type", "audio/mpeg")
                        self.send_header("Access-Control-Allow-Origin", "*")
                        self.end_headers()
                        self.wfile.write(audio)
                        return
                except urllib.error.HTTPError as he:
                    err_msg = f"{mdl}:{he.code}:{he.read().decode('utf-8','ignore')[:150]}"
                except Exception as ex:
                    err_msg = str(ex)
            raise Exception(err_msg or "Voice Server Error")
        except Exception as e:
            self.send_response(400)
            self.send_header("Content-Type", "application/json")
            self.send_header("Access-Control-Allow-Origin", "*")
            self.end_headers()
            self.wfile.write(json.dumps({"error": str(e)}).encode())
            

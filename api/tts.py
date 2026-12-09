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
                clean_b64 = ref_b64.split(",", 1)[-1].strip()
                raw_bytes = base64.b64decode(clean_b64)
            elif ref_url:
                req_u = urllib.request.Request(ref_url, headers={"User-Agent": "Mozilla/5.0"})
                raw_bytes = urllib.request.urlopen(req_u, timeout=15).read()

            api_base = "https://" + ".".join(["api", "fish", "audio"])

            # Fish Audio Reference Model Create/Cache or Direct Reference
            ref_id = ""
            if raw_bytes:
                boundary = "----FruxaBoundary7MA4YWxkTrZu0gW"
                parts = []
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"visibility\"\r\n\r\nprivate\r\n".encode())
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"type\"\r\n\r\ntts\r\n".encode())
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"title\"\r\n\r\nfruxa_ref\r\n".encode())
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"train_mode\"\r\n\r\nfast\r\n".encode())
                parts.append(f"--{boundary}\r\nContent-Disposition: form-data; name=\"voices\"; filename=\"ref.wav\"\r\nContent-Type: audio/wav\r\n\r\n".encode() + raw_bytes + b"\r\n")
                parts.append(f"--{boundary}--\r\n".encode())
                m_body = b"".join(parts)
                try:
                    m_req = urllib.request.Request(f"{api_base}/model", data=m_body, method="POST")
                    m_req.add_header("Authorization", f"Bearer {key}")
                    m_req.add_header("Content-Type", f"multipart/form-data; boundary={boundary}")
                    m_res = json.loads(urllib.request.urlopen(m_req, timeout=25).read().decode("utf-8"))
                    ref_id = m_res.get("_id", "")
                except Exception:
                    ref_id = ""

            payload_obj = {
                "text": text,
                "format": "mp3",
                "chunk_length": 200,
                "normalize": True
            }
            if ref_id:
                payload_obj["reference_id"] = ref_id
            elif raw_bytes:
                payload_obj["references"] = [{"audio": base64.b64encode(raw_bytes).decode("ascii"), "text": ""}]

            data = json.dumps(payload_obj).encode("utf-8")
            for mdl in ["s1", "speech-1.6", "speech-1.5"]:
                try:
                    req = urllib.request.Request(f"{api_base}/v1/tts", data=data, method="POST")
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
            

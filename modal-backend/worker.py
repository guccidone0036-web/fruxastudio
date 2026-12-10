"""Internal Modal GPU worker prototype for Fruxa Studio.

This is not a public API. Do not expose it until authentication, quota,
compute-budget monitoring, storage access controls, and tests are complete.
"""
import base64
import json
import os
import random
import re
import tempfile
import urllib.parse
import urllib.request
import uuid
from datetime import datetime, timezone
from pathlib import Path

import modal

APP_NAME = "fruxa-studio-voice-worker"
MODEL_REPO = "https://huggingface.co/spaces/ResembleAI/Chatterbox-Multilingual-TTS-hi"
MODEL_REVISION = "7419a0506e0ea8ec4ed3ea8426df1c0363a7a6e5"
VOICE_BASE = (
    "https://raw.githubusercontent.com/guccidone0036-web/"
    "fruxastudio/6ae098940abf37168e47e1618b51299d8a135519/voices/"
)

VOICE_FILES = {
    "Shima": "01_shima_child_girl.mp3",
    "Diya": "02_diya_child_girl.mp3",
    "Riya": "03_riya_child_girl.mp3",
    "Zoya": "04_zoya_young_woman.mp3",
    "Neha": "05_neha_young_woman.mp3",
    "Kavita": "06_kavita_adult_woman.mp3",
    "Ananya": "07_ananya_adult_woman.mp3",
    "Sunita": "08_sunita_adult_woman.mp3",
    "Priya": "09_priya_adult_woman.mp3",
    "Meera": "10_meera_adult_woman.mp3",
    "Pooja": "11_pooja_adult_woman.mp3",
    "Raju": "12_raju_young_man.mp3",
    "Vikram": "13_vikram_young_man.mp3",
    "Nikhil": "14_nikhil_young_man.mp3",
    "Karan": "15_karan_young_man.mp3",
    "Chintu": "16_chintu_young_boy.mp3",
    "Raj": "17_raj_senior_man.mp3",
    "Aarav": "18_aarav_adult_man.mp3",
    "Rameshwar": "19_rameshwar_senior_man.mp3",
    "Kabir": "20_kabir_adult_man.mp3",
    "Suresh": "21_suresh_senior_man.mp3",
    "Mahesh": "22_mahesh_senior_man.mp3",
}

EXAGGERATION = 0.35
CFG_WEIGHT = 0.5
TEMPERATURE = 0.1
RANDOM_SEED = 4
CHUNK_CHARS = 220
MAX_SCRIPT_CHARS = 100_000  # provisional guard; final limit must be based on measured duration
MODEL_DIR = "/opt/fruxa/chatterbox-hi"
MODEL_CACHE_DIR = "/model-cache"
MODEL = None
OUTPUT_DIR = "/outputs"

app = modal.App(APP_NAME)
output_volume = modal.Volume.from_name("fruxa-audio-output", create_if_missing=True)
model_cache_volume = modal.Volume.from_name("fruxa-model-cache", create_if_missing=True)

image = (
    modal.Image.debian_slim(python_version="3.11")
    .apt_install("git", "ffmpeg")
    .run_commands(
        f"git clone {MODEL_REPO} {MODEL_DIR}",
        f"cd {MODEL_DIR} && git checkout {MODEL_REVISION}",
    )
    # Install inference dependencies directly. The Space app and Gradio are never run or installed.
    .pip_install(
        "torch==2.8.0", "torchaudio==2.8.0", "numpy==1.26.0",
        "resampy==0.4.3", "librosa==0.10.0", "s3tokenizer",
        "transformers==4.46.3", "diffusers==0.29.0", "omegaconf==2.3.0",
        "resemble-perth==1.0.1", "silero-vad==5.1.2",
        "conformer==0.3.2", "safetensors", "requests",
    )
)

def _current_month_start() -> str:
    return datetime.now(timezone.utc).date().replace(day=1).isoformat()

def _admin_request(path: str, method: str = "GET", payload: dict | None = None):
    base = os.environ.get("SUPABASE_URL", "").rstrip("/")
    key = os.environ.get("SUPABASE_SERVICE_ROLE_KEY", "")
    if not base.startswith("https://") or not key:
        raise RuntimeError("Billing guard is not configured; generation is blocked.")
    data = None if payload is None else json.dumps(payload).encode("utf-8")
    request = urllib.request.Request(base + "/rest/v1/" + path, data=data, headers={
        "apikey": key, "Authorization": "Bearer " + key, "Content-Type": "application/json",
        "Accept": "application/json", "Prefer": "return=representation",
    }, method=method)
    with urllib.request.urlopen(request, timeout=12) as response:
        raw = response.read()
    return json.loads(raw.decode("utf-8")) if raw else None

def _pause_and_alert(reason: str) -> None:
    already_alerted = _pause_compute_budget(reason)
    if not already_alerted and _send_owner_gmail_alert(
        "Fruxa Studio: voice generation paused at the $25 Modal budget guard",
        reason + "\n\nFruxa has blocked new voice generation and stops active generation at the next chunk boundary. The account owner must review Modal Usage & Billing before any restart."
    ):
        _admin_request(
            "compute_budget?" + urllib.parse.urlencode({"month_start":"eq." + _current_month_start()}),
            "PATCH",
            {"billing_alert_sent_at": datetime.now(timezone.utc).isoformat()},
        )


def _pause_and_alert(reason: str) -> None:
    already_alerted = _pause_compute_budget(reason)
    if not already_alerted and _send_owner_gmail_alert(
        "Fruxa Studio: voice generation paused at the $25 Modal budget guard",
        reason + "\n\nFruxa has blocked new voice generation and stops active generation at the next chunk boundary. The account owner must review Modal Usage & Billing before any restart."
    ):
        _admin_request(
            "compute_budget?" + urllib.parse.urlencode({"month_start":"eq." + _current_month_start()}),
            "PATCH",
            {"billing_alert_sent_at": datetime.now(timezone.utc).isoformat()},
        )


def assert_compute_allowed() -> None:
    query = urllib.parse.urlencode({"month_start":"eq." + _current_month_start(),"select":"paused,billing_pause_reason","limit":"1"})
    rows = _admin_request("compute_budget?" + query)
    if not isinstance(rows, list) or not rows or rows[0].get("paused") is not False:
        raise RuntimeError("Fruxa voice generation paused or billing guard unavailable.")
    try:
        summary = modal.Workspace.from_context().billing.summary()
        metered_cost = float(summary.metered_cost)
    except Exception as exc:
        reason = "Modal billing status could not be verified; generation is paused fail-closed: " + type(exc).__name__
        _pause_and_alert(reason)
        raise RuntimeError("Fruxa voice generation stopped because Modal billing could not be verified.") from exc
    if metered_cost >= 25.0:
        reason = "Modal metered cost reached the $25.00 USD Fruxa cutoff: $" + format(metered_cost, ".4f")
        _pause_and_alert(reason)
        raise RuntimeError("Fruxa voice generation stopped: the $25 Modal usage cutoff has been reached.")


def _send_owner_gmail_alert(subject: str, body: str) -> bool:
    owner = os.environ.get("FRUXA_OWNER_EMAIL", "").strip()
    client_id = os.environ.get("GOOGLE_OAUTH_CLIENT_ID", "")
    client_secret = os.environ.get("GOOGLE_OAUTH_CLIENT_SECRET", "")
    refresh_token = os.environ.get("GMAIL_REFRESH_TOKEN", "")
    if not all((owner, client_id, client_secret, refresh_token)): return False
    token_req = urllib.request.Request("https://oauth2.googleapis.com/token", data=urllib.parse.urlencode({
        "client_id":client_id,"client_secret":client_secret,"refresh_token":refresh_token,"grant_type":"refresh_token"
    }).encode("utf-8"), headers={"Content-Type":"application/x-www-form-urlencoded"}, method="POST")
    with urllib.request.urlopen(token_req, timeout=12) as response:
        access_token = json.loads(response.read().decode("utf-8"))["access_token"]
    raw_message = ("To: " + owner + "\r\nSubject: " + subject + "\r\nContent-Type: text/plain; charset=utf-8\r\n\r\n" + body).encode("utf-8")
    raw = base64.urlsafe_b64encode(raw_message).decode("ascii").rstrip("=")
    send_req = urllib.request.Request("https://gmail.googleapis.com/gmail/v1/users/me/messages/send",
        data=json.dumps({"raw":raw}).encode("utf-8"), headers={"Authorization":"Bearer " + access_token,"Content-Type":"application/json"}, method="POST")
    with urllib.request.urlopen(send_req, timeout=12) as response: response.read()
    return True

def _pause_compute_budget(reason: str) -> bool:
    month = _current_month_start()
    query = urllib.parse.urlencode({"month_start":"eq." + month,"select":"billing_alert_sent_at","limit":"1"})
    rows = _admin_request("compute_budget?" + query)
    alerted = bool(rows and rows[0].get("billing_alert_sent_at"))
    pause = {"paused":True,"billing_pause_reason":reason[:300],"updated_at":datetime.now(timezone.utc).isoformat()}
    if rows:
        _admin_request("compute_budget?" + urllib.parse.urlencode({"month_start":"eq." + month}),"PATCH",pause)
    else:
        _admin_request("compute_budget","POST",{"month_start":month,"cap_usd":25,"used_usd":0,"reserved_usd":0,**pause})
    return alerted

@app.function(schedule=modal.Cron("*/1 * * * *"), cpu=1, memory=1024, timeout=90, max_containers=1)
def monitor_modal_billing():
    """Pause Fruxa at $25 of metered usage, or fail closed if billing is unavailable."""
    try:
        summary = modal.Workspace.from_context().billing.summary()
        metered_cost = float(summary.metered_cost)
        if metered_cost >= 25.0:
            reason = "Modal metered cost reached the $25.00 USD Fruxa cutoff: $" + format(metered_cost, ".4f")
            _pause_and_alert(reason)
            return {"status":"paused","reason":reason}
        return {"status":"within_25_usd_cutoff","metered_cost_usd":metered_cost}
    except Exception as exc:
        reason = "Modal billing status could not be verified; fail-closed pause applied: " + type(exc).__name__
        _pause_and_alert(reason)
        return {"status":"paused","reason":reason}

def split_text(text: str, max_chars: int = CHUNK_CHARS) -> list[str]:
    sentences = re.split(r"(?<=[।.!?])\s+", text)
    chunks, current = [], ""
    for sentence in sentences:
        sentence = sentence.strip()
        if not sentence:
            continue
        while len(sentence) > max_chars:
            cut = sentence.rfind(" ", 0, max_chars + 1)
            if cut <= 0:
                cut = max_chars
            piece, sentence = sentence[:cut].strip(), sentence[cut:].strip()
            if piece:
                if current:
                    chunks.append(current)
                    current = ""
                chunks.append(piece)
        if not sentence:
            continue
        candidate = (current + " " + sentence).strip()
        if len(candidate) <= max_chars:
            current = candidate
        else:
            if current:
                chunks.append(current)
            current = sentence
    if current:
        chunks.append(current)
    return chunks

@app.function(
    image=image,
    gpu="T4",
    cpu=4,
    memory=16384,
    timeout=60 * 60 * 3,
    max_containers=1,
    volumes={OUTPUT_DIR: output_volume, MODEL_CACHE_DIR: model_cache_volume},
)
def generate_to_volume(text: str, voice_name: str, job_id: str | None = None) -> dict:
    """Internal prototype: synthesize sequential chunks and save one WAV artifact."""
    global MODEL
    import sys
    import requests
    import numpy as np
    import torch
    import torchaudio
    from pathlib import Path

    text = (text or "").strip()
    if not text:
        raise ValueError("Hindi script is required.")
    if len(text) > MAX_SCRIPT_CHARS:
        raise ValueError("Script exceeds the provisional safety limit.")
    if voice_name not in VOICE_FILES:
        raise ValueError("Unknown reference voice.")
    assert_compute_allowed()

    # This worker is intentionally not a public endpoint. A trusted API must
    # authenticate the user, check their plan/quota, and check the global $25
    # compute stop flag before calling this function.
    sys.path.insert(0, MODEL_DIR)
    from chatterbox.src.chatterbox.tts import ChatterboxTTS

    reference_file = VOICE_FILES[voice_name]
    reference_path = Path(tempfile.gettempdir()) / reference_file
    if not reference_path.exists():
        response = requests.get(VOICE_BASE + reference_file, timeout=90)
        response.raise_for_status()
        reference_path.write_bytes(response.content)

    if MODEL is None:
        # Persist Hugging Face Hub checkpoint downloads on a Modal Volume so
        # later containers reuse the cached files instead of downloading again.
        os.environ["HF_HOME"] = f"{MODEL_CACHE_DIR}/huggingface"
        MODEL = ChatterboxTTS.from_pretrained("cuda")
        model_cache_volume.commit()
    model = MODEL
    torch.manual_seed(RANDOM_SEED)
    torch.cuda.manual_seed_all(RANDOM_SEED)
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    audio_parts = []
    for part in split_text(text):
        assert_compute_allowed()
        wav = model.generate(
            part,
            audio_prompt_path=str(reference_path),
            exaggeration=EXAGGERATION,
            temperature=TEMPERATURE,
            cfg_weight=CFG_WEIGHT,
        )
        audio_parts.append(wav.detach().cpu().reshape(-1))

    combined = torch.cat(audio_parts).numpy().astype(np.float32)
    job_id = job_id or uuid.uuid4().hex
    if not re.fullmatch(r"[a-f0-9]{32}", job_id):
        raise ValueError("Invalid job identifier.")
    output_path = Path(OUTPUT_DIR) / f"{job_id}.wav"
    torchaudio.save(str(output_path), torch.from_numpy(combined).unsqueeze(0), model.sr)
    output_volume.commit()
    return {
        "job_id": job_id,
        "artifact": str(output_path),
        "sample_rate": int(model.sr),
        "audio_seconds": round(len(combined) / model.sr, 2),
        "voice": voice_name,
        "status": "prototype_complete",
    }

@app.local_entrypoint()
def smoke_test():
    print("Modal worker definition loaded. No generation or deployment was started.")

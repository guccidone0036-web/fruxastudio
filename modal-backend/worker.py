"""Internal Modal GPU worker prototype for Fruxa Studio.

This is not a public API. Do not expose it until authentication, quota,
compute-budget monitoring, storage access controls, and tests are complete.
"""
import os
import random
import re
import tempfile
import uuid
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

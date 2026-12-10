import os
import re
import random
import tempfile
import requests
import numpy as np
import torch
import gradio as gr
import spaces

# Keep the official Hindi Space's bundled chatterbox/ source directory.
from chatterbox.src.chatterbox.tts import ChatterboxTTS

MODEL = None
# Hugging Face ZeroGPU supports CUDA placement through its runtime.
TARGET_DEVICE = "cuda"

# These are the 22 reference recordings already stored in Fruxa Studio.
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

VOICE_BASE = (
    "https://raw.githubusercontent.com/guccidone0036-web/"
    "fruxastudio/main/voices/"
)

# User-selected natural/realistic baseline from the Hindi demo.
EXAGGERATION = 0.35
CFG_WEIGHT = 0.5
TEMPERATURE = 0.1
RANDOM_SEED = 4
MAX_CHARS = 3000
CHUNK_CHARS = 220


def get_model():
    global MODEL
    if MODEL is None:
        print(f"Loading Hindi model on {TARGET_DEVICE}...")
        try:
            MODEL = ChatterboxTTS.from_pretrained(TARGET_DEVICE)
        except Exception as exc:
            if TARGET_DEVICE != "cuda":
                raise
            print(f"CUDA initialization failed; falling back to CPU: {exc}")
            MODEL = ChatterboxTTS.from_pretrained("cpu")
        print(f"Model loaded on {MODEL.device}.")
    return MODEL


def get_reference_path(voice_name):
    filename = VOICE_FILES.get(voice_name)
    if not filename:
        raise gr.Error("Please select one of the 22 reference voices.")

    target = os.path.join(tempfile.gettempdir(), filename)
    if not os.path.exists(target) or os.path.getsize(target) == 0:
        response = requests.get(VOICE_BASE + filename, timeout=60)
        response.raise_for_status()
        with open(target, "wb") as f:
            f.write(response.content)
    return target


def split_text(text, max_chars=CHUNK_CHARS):
    """Split long Hindi text at sentence/word boundaries for stable inference."""
    sentences = re.split(r"(?<=[।.!?])\s+", text)
    chunks = []
    current = ""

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


@spaces.GPU
def generate_audio(text, voice_name):
    text = (text or "").strip()
    if not text:
        raise gr.Error("Please enter Hindi text.")
    if len(text) > MAX_CHARS:
        raise gr.Error("Maximum 3000 characters are allowed.")

    reference_path = get_reference_path(voice_name)
    model = get_model()
    device = str(model.device)
    chunks = split_text(text)
    generated = []

    # Fixed seed and the exact values selected by the user.
    torch.manual_seed(RANDOM_SEED)
    if torch.cuda.is_available():
        torch.cuda.manual_seed(RANDOM_SEED)
        torch.cuda.manual_seed_all(RANDOM_SEED)
    random.seed(RANDOM_SEED)
    np.random.seed(RANDOM_SEED)

    for part in chunks:
        wav = model.generate(
            part,
            audio_prompt_path=reference_path,
            exaggeration=EXAGGERATION,
            temperature=TEMPERATURE,
            cfg_weight=CFG_WEIGHT,
        )
        generated.append(wav.detach().cpu().reshape(-1))

    combined = torch.cat(generated).numpy().astype(np.float32)
    return (model.sr, combined)


with gr.Blocks(title="Fruxa Studio — 22 Hindi Voices") as demo:
    gr.Markdown(
        "# Fruxa Studio — 22 Hindi Reference Voices\n"
        "Choose one of the 22 reference voices and enter Hindi dialogue. "
        "Use only recordings you own or have permission to use."
    )
    with gr.Row():
        with gr.Column():
            text_input = gr.Textbox(
                label="Hindi text (maximum 3000 characters)",
                value="नमस्ते दोस्तों, मेरा नाम शिमा है।",
                lines=6,
                max_lines=12,
            )
            voice_input = gr.Dropdown(
                choices=list(VOICE_FILES.keys()),
                value="Shima",
                label="Choose reference voice (22 available)",
            )
            run_button = gr.Button("Generate audio", variant="primary")
        with gr.Column():
            output_audio = gr.Audio(label="Generated Hindi audio", type="numpy")
    gr.Markdown(
        "Natural baseline: Exaggeration 0.35 · CFG/Pace 0.5 · "
        "Temperature 0.1 · Seed 4"
    )
    run_button.click(
        fn=generate_audio,
        inputs=[text_input, voice_input],
        outputs=output_audio,
    )

demo.queue(max_size=4).launch()

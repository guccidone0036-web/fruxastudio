import os
import tempfile
import requests
import numpy as np
import torch
import gradio as gr
import spaces

# The official Hindi Space keeps the Chatterbox source under ./chatterbox.
# Duplicate the official Hindi Space first so that this source directory is present.
from chatterbox.src.chatterbox.tts import ChatterboxTTS

DEVICE = "cuda" if torch.cuda.is_available() else "cpu"
MODEL = None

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

def get_model():
    global MODEL
    if MODEL is None:
        MODEL = ChatterboxTTS.from_pretrained(DEVICE)
    return MODEL

def get_reference_path(voice_name):
    filename = VOICE_FILES.get(voice_name)
    if not filename:
        raise gr.Error("Please select a valid reference voice.")
    target = os.path.join(tempfile.gettempdir(), filename)
    if not os.path.exists(target) or os.path.getsize(target) == 0:
        response = requests.get(VOICE_BASE + filename, timeout=45)
        response.raise_for_status()
        with open(target, "wb") as f:
            f.write(response.content)
    return target

@spaces.GPU
def generate_audio(text, voice_name, expressiveness):
    text = (text or "").strip()
    if not text:
        raise gr.Error("Please enter Hindi text.")
    if len(text) > 300:
        raise gr.Error("This first test supports up to 300 characters.")
    reference_path = get_reference_path(voice_name)
    model = get_model()
    wav = model.generate(
        text,
        audio_prompt_path=reference_path,
        exaggeration=float(expressiveness),
        temperature=0.8,
        cfg_weight=0.5,
    )
    audio = wav.squeeze(0).detach().cpu().numpy()
    return (model.sr, audio)

with gr.Blocks(title="Fruxa Studio — Hindi Voice Test") as demo:
    gr.Markdown(
        "# Fruxa Studio — Hindi Voice Test\n"
        "Private test backend for the 22 reference voices. "
        "Use only voices you own or have permission to use."
    )
    with gr.Row():
        with gr.Column():
            text_input = gr.Textbox(
                label="Hindi text (maximum 300 characters)",
                value="नमस्ते दोस्तों, मेरा नाम शिमा है।",
                lines=4,
                max_lines=6,
            )
            voice_input = gr.Dropdown(
                choices=list(VOICE_FILES.keys()),
                value="Shima",
                label="Reference voice",
            )
            expressiveness = gr.Slider(
                minimum=0.25,
                maximum=1.0,
                value=0.5,
                step=0.05,
                label="Expressiveness (not an emotion selector)",
            )
            run_button = gr.Button("Generate test audio", variant="primary")
        with gr.Column():
            output_audio = gr.Audio(label="Generated Hindi audio", type="numpy")
    run_button.click(
        fn=generate_audio,
        inputs=[text_input, voice_input, expressiveness],
        outputs=output_audio,
    )

demo.queue(max_size=8).launch()

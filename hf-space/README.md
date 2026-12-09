# Fruxa Studio — Chatterbox Hindi test backend

This is an isolated prototype. It does not change the live Vercel app or the main branch.

## Why this is a separate Space

The current Fruxa Vercel API calls Fish Audio. Chatterbox requires model weights and PyTorch inference, so it should run on a GPU-capable Hugging Face Space rather than inside the existing Vercel function.

The official Hindi demo uses the Chatterbox source package under a `chatterbox/` directory and loads its Hindi model with `ChatterboxTTS.from_pretrained(DEVICE)`. This prototype follows that loader pattern.

## First deployment

1. In Hugging Face, duplicate the official Space: `ResembleAI/Chatterbox-Multilingual-TTS-hi`.
2. Keep the duplicated Space's existing `chatterbox/` source directory.
3. Copy this folder's `app.py` and `requirements.txt` into the root of the duplicated Space, replacing its matching files.
4. Choose the ZeroGPU hardware option if available, then wait for the Space to build and start.
5. Test one reference voice (Shima) with a short Hindi sentence first.

The app downloads the selected reference audio from the Fruxa repository's public `main/voices/` folder. It does not send a Fish Audio key or call Fish Audio.

## Current prototype limits

- One text request is limited to 300 characters, matching the official demo's conservative input limit.
- Expressiveness is a numeric intensity control, not a reliable happy/sad/angry emotion classifier.
- Test one voice first; do not assume all 22 reference samples will clone equally well.
- Free ZeroGPU capacity may be queued, rate-limited, or unavailable at busy times. This is a test backend, not a guaranteed always-on production server.
- Generated audio is model-watermarked according to the Chatterbox project documentation.

## Next stage

After the Space starts and one voice produces audio, connect the Fruxa Studio frontend to this Space and then test the remaining 21 reference samples. Do not merge this branch into `main` until those tests pass.

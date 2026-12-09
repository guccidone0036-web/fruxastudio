# Fruxa Studio — 22 Hindi Reference Voice Test

This isolated prototype uses the 22 reference recordings already stored in the Fruxa Studio repository. It does not change the live Vercel app or the `main` branch.

## Included voices

Shima, Diya, Riya, Zoya, Neha, Kavita, Ananya, Sunita, Priya, Meera, Pooja, Raju, Vikram, Nikhil, Karan, Chintu, Raj, Aarav, Rameshwar, Kabir, Suresh, and Mahesh.

Each selection loads its matching file from `main/voices/`. Voice similarity and quality must be tested individually; the fact that a sample is listed does not guarantee equal cloning quality for all 22.

## Natural baseline

The prototype uses the user's selected settings:
- Exaggeration: 0.35
- CFG/Pace: 0.5
- Temperature: 0.1
- Random seed: 4

The seed is set before each generation request. These settings are a starting point, not a guarantee that every voice will sound identical to the demo.

## Text length

The UI accepts up to 3,000 characters and splits long text at sentence and word boundaries into smaller inference chunks. The audio chunks are concatenated in order. Long requests may take longer or exceed free GPU session limits.

## First deployment

1. Duplicate the official Hindi Chatterbox Space: https://huggingface.co/spaces/ResembleAI/Chatterbox-Multilingual-TTS-hi
2. Keep the duplicated Space's existing `chatterbox/` source directory and model setup.
3. Copy this folder's `app.py` and `requirements.txt` into the root of the duplicated Space, replacing its matching files.
4. Choose the available ZeroGPU hardware option if offered, then wait for the Space to build.
5. Test each reference voice with the same short Hindi sentence and compare the results.

The app downloads the selected reference audio from the public Fruxa Studio repository. It does not send a Fish Audio key or call Fish Audio.

## Current limitations

- This is a prototype, not yet connected to the live Fruxa Studio frontend.
- Happy/sad/angry/fear emotion selection is not implemented as a dependable control yet. Exaggeration is not the same thing as a semantic emotion selector.
- Free ZeroGPU capacity may be queued, rate-limited, or unavailable at busy times; continuous free hosting is not guaranteed.
- Generated audio may include the model's watermarking.
- Do not merge this branch into `main` until deployment and all 22 reference voices have been tested.

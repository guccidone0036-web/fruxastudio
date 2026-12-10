# Fruxa Studio Modal Backend

This folder is the isolated Modal migration target. It does not replace the existing prototype, modify the live frontend, or deploy anything. Modal is the only planned compute/hosting platform.

## Product rules

- Use the dedicated Hindi Chatterbox model and only the 22 Fruxa Studio reference recordings.
- Preserve the selected natural-sounding baseline: exaggeration 0.35, CFG weight 0.5, temperature 0.1, random seed 4.
- A single user action may submit a long script (target: 30–40 minutes of final audio). The backend may split inference into bounded chunks and combine them into one result.
- Keep emotion selection as an explicit feature flag until voice-by-voice tests show which controls reliably affect emotion. Do not claim that exaggeration is a semantic emotion control.
- Never log submitted scripts or generated audio.
- Require authenticated server-side identity before generation. Enforce monthly per-account duration entitlements server-side; never trust plan or quota values sent by the browser.
- Plan entitlements:
  - Free: 5 minutes of voice generation; no image upscaler.
  - Basic: ₹100/month, 60 minutes of voice generation; image upscaler enabled.
  - Premium: ₹200/month, 140 minutes of voice generation; image upscaler enabled.
- Keep plan checks and image-upscaler access in the trusted backend, not in client-only UI logic.

## Compute budget protection

- The application must stop accepting new generation jobs when verified current-month Modal compute usage reaches $25.
- Attempt to let already-running jobs finish before pausing new work.
- Resume only after the next monthly credit period and a fresh usage check.
- A warning threshold is intentionally not hard-coded yet; it needs the owner's confirmation.
- This application-side guard is not a guaranteed provider billing cap. Configure a provider-side workspace budget/spend limit where available, monitor the Modal dashboard, and have an adult account owner review billing settings. Active jobs, reporting delays, and non-compute charges can cause overshoot.

## Hosting clarification

- Modal runs the GPU worker and is the planned compute host. We are not creating or paying for a Hugging Face Space, Gradio app, or Hugging Face Docker runtime.
- The current pinned Hindi inference source is downloaded from the public Hindi Chatterbox Space repository during Modal image build, but its app is not launched and Gradio is not installed. This is source-code retrieval, not hosted compute.
- The dedicated Hindi model checkpoints are published in a public model repository. Modal downloads them for inference; no Hugging Face GPU/Space subscription is part of this design.
- If the owner later wants zero Hugging Face download dependency, the model files can be mirrored into an owner-controlled Modal Volume after checking model license and storage size. The Hindi checkpoint is roughly 2.1 GB, so this should be done deliberately.

## Intended architecture

1. Existing Fruxa Studio frontend authenticates users with Google sign-in.
2. Trusted backend verifies the identity token and obtains the stable provider subject ID.
3. Trusted entitlement service checks the plan, remaining monthly audio minutes, and global compute stop state.
4. A job API accepts one long script, selected voice, and supported options; it returns a job ID immediately.
5. GPU workers process bounded text chunks, preserve order, combine the audio, and store the result in approved storage.
6. The client polls job status and downloads the combined audio after authorization.
7. Usage is charged to the account only after successful generation, using actual generated audio duration and an idempotent job record.

## Safety and reliability requirements

- Do not rely on disposable-email blocking as the sole duplicate-account control. Use the Google identity subject ID, rate limits, and abuse monitoring; no email-only method guarantees one human per account.
- Do not expose Modal credentials, storage credentials, or privileged service keys to the browser.
- Do not deploy or connect this backend to the live site until model tests, quota tests, security review, and owner approval are complete.
- Test all 22 reference voices individually. Listing a voice does not guarantee its quality or compatibility.
- Preserve failed-job status and avoid charging a user's audio quota for failed jobs.
- Apply bounded concurrency and request-size limits to protect compute spend.

## Migration status

- [x] Existing Hugging Face prototype inspected.
- [x] Initial isolated Modal GPU worker prototype added (`worker.py`); it installs inference dependencies directly, does not install or launch Gradio, and persists downloaded checkpoints in a Modal Volume. Not yet built or run against the model.
- [ ] Long-job API and status handling (worker currently writes an internal artifact to a Modal Volume; no user-facing job API yet).
- [ ] Trusted authentication and per-user quota enforcement.
- [ ] Monthly compute-usage guard and provider-side budget review (not implemented; worker must only be called through a trusted gate).
- [ ] Test all 22 voices and measure real GPU cost per generated audio minute.
- [ ] Owner approval before any deployment or live integration.

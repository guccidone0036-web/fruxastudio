# Fruxa Studio Modal Backend

This folder is the isolated Modal migration target. It does not replace the existing prototype, modify the live frontend, or deploy anything. Modal is the only planned compute/hosting platform.

## Product rules

- Use the dedicated Hindi Chatterbox model and only the 22 Fruxa Studio reference recordings.
- Preserve the selected natural-sounding baseline: exaggeration 0.35, CFG weight 0.5, temperature 0.1, random seed 4.
- A single user action may submit a long script (target: 30–40 minutes of final audio). The backend may split inference into bounded chunks and combine them into one result.
- Keep emotion selection as an explicit feature flag until voice-by-voice tests show which controls reliably affect emotion. Do not claim that exaggeration is a semantic emotion control.
- Never log submitted scripts or generated audio.
- Require authenticated server-side identity before generation. Enforce one lifetime Free quota per browser-profile token (shared across accounts) and monthly paid duration entitlements server-side; never trust plan or quota values sent by the browser.
- Plan entitlements:
  - Free: 2 minutes lifetime per persistent browser-profile token, shared across accounts on that profile; no image upscaler.
  - Basic: ₹100/month, 60 minutes of voice generation per billing month; image upscaler enabled.
  - Premium: ₹200/month, 140 minutes of voice generation per billing month; image upscaler enabled.
- Keep plan checks and image-upscaler access in the trusted backend, not in client-only UI logic.

## Compute budget protection

- The application must stop accepting new generation jobs when verified current-month Modal compute usage reaches $25 USD, preserving the intended $5 USD buffer from the $30 credit target.
- Attempt to let already-running jobs finish before pausing new work.
- Resume only after the next monthly credit period and a fresh usage check.
- A warning threshold is intentionally not hard-coded yet; it needs the owner's confirmation.
- This application-side guard is not a guaranteed provider billing cap. A provider-side workspace spend limit has not yet been verified for this account. An adult account owner must review current Modal billing controls and confirm whether a true provider-side cap is available before deployment. Active jobs, reporting delays, and non-compute charges can cause overshoot.

## Hosting clarification

- Modal runs the GPU worker and is the planned compute host. We are not creating or paying for a Hugging Face Space, Gradio app, or Hugging Face Docker runtime.
- The current pinned Hindi inference source is downloaded from the public Hindi Chatterbox Space repository during Modal image build, but its app is not launched and Gradio is not installed. This is source-code retrieval, not hosted compute.
- The Hindi model card documents a dedicated Hindi single-language fine-tune (`t3_hi.safetensors`) with multilingual vocabulary shape 2454 and S3 speech vocabulary shape 8194. The Hindi inference code is pinned to commit `7419a0506e0ea8ec4ed3ea8426df1c0363a7a6e5`. That commit updates `tts.py` to use `ResembleAI/Chatterbox-Multilingual-hi` for the Hindi T3 checkpoint and V3 S3Gen checkpoint, while reusing shared base assets from `ResembleAI/chatterbox`. The demo app imports `ChatterboxTTS` from `chatterbox.src.chatterbox.tts`, loads it with `ChatterboxTTS.from_pretrained(DEVICE)` where `DEVICE` is CUDA when available, and calls `generate()` without a `language_id` argument. The worker now matches this single-language Hindi API. A real Modal load/generation test remains unverified.
- The Modal Volume `fruxa-model-cache` is wired to cache Hugging Face Hub downloads, but that cache wiring alone does not prove the correct Hindi checkpoint is being downloaded. No Hugging Face GPU/Space subscription is part of this design.
- This still uses the public model repository as the initial download source. Removing that download dependency entirely would require a separate license and storage review before mirroring model files.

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

## Privacy and billing gates before any real generation

- Important Modal retention detail: Modal's published security documentation says Function inputs and outputs can be retained for up to 7 days. This worker currently receives the user's script as a Modal Function input. That conflicts with the project's no-script-retention requirement. Do not send real user scripts or deploy this worker until the request path is redesigned for an acceptable retention policy, or the owner explicitly revises the policy after reviewing Modal's terms.
- The worker writes generated WAV files to a persistent Modal Volume. A private, authenticated download path and automatic deletion/retention policy are not implemented yet.
- The application-level global compute ledger is set to pause new jobs at **$25 USD per UTC month**, leaving the intended **$5 USD buffer** from the $30 credit target. This is not a provider-side hard spending cap and cannot guarantee zero out-of-pocket charges.
- The SQL migration is a repository artifact only. It has not been applied to the hosted Supabase project, and no live schema or auth settings have been changed.
- The working branch now has a Google OAuth frontend shell, Gmail/Google identity checks, Supabase config and account-usage API endpoints, and security headers. The old localStorage mock login, Fish Audio key handling, browser-token backup, browser voice-cloning prototype, canvas upscaler, and Hugging Face Space files were removed from this branch. The generation API intentionally returns a disabled response and never accepts scripts until the privacy and cost gates are resolved.

## Migration status

- [x] Existing Hugging Face prototype inspected.
- [x] Initial isolated Modal GPU worker prototype added (`worker.py`); it installs inference dependencies directly, does not install or launch Gradio, and persists downloaded checkpoints in a Modal Volume. Not yet built or run against the model.
- [ ] Long-job API and status handling (worker currently writes an internal artifact to a Modal Volume; no user-facing job API yet).
- [ ] Configure the existing Fruxa Studio Supabase project and implement Google OAuth/JWT verification; no auth schema or production integration has been completed.
- [ ] Trusted authentication and per-user quota enforcement.
- [ ] Modal workspace/account setup and a verified usage source for the $25 stop guard (not implemented; worker must only be called through a trusted gate).
- [x] Match the pinned Hindi demo loader and single-language `generate()` call (no `language_id` argument).
- [x] Verify the pinned source revision uses the same Hindi loader and single-language inference API.
- [ ] Pin immutable revisions for the Hindi and shared base model-weight repositories; the current `from_pretrained()` code downloads model assets from their default revisions.
- [ ] Run a controlled Modal model-load and short audio test with owner-approved compute.
- [ ] Test all 22 voices and measure real GPU cost per generated audio minute.
- [ ] Owner approval before any deployment or live integration.


## Owner dashboard and billing auto-pause

- Owner dashboard is shown only when authenticated Gmail exactly matches server-side `FRUXA_OWNER_EMAIL`. It reports all users, users active over 30 days, each account's generated audio duration, and all-user total voice hours from succeeded generation jobs.
- `profiles.email` and `profiles.last_seen_at` are maintained by the SQL migration and account endpoint. Owner API uses `SUPABASE_SERVICE_ROLE_KEY` only server-side.
- A Modal scheduled monitor checks `Workspace.billing.summary().metered_cost` every minute and pauses Fruxa at **$25 USD**. The worker also checks the same threshold before model load and each text chunk; an unreadable billing summary pauses generation fail-closed. The account owner/guardian must set Modal's provider-side Workspace budget to $25 USD before deployment. Do not describe this as a hard outer cap: the provider-side limit has not been verified for this account. Billing data may be delayed by minutes, so the app-side monitor is not an exact real-time cap by itself.
- Gmail alerts require Modal Secret values `FRUXA_OWNER_EMAIL`, `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. Gmail refresh token must be created and approved by the adult account owner with Gmail send permission.
- This is an application emergency stop. It does not stop unrelated Modal apps, and provider billing data may lag. A verified provider-side spend limit would be the primary safeguard; until confirmed, the $25 application guard is only a best-effort stop.

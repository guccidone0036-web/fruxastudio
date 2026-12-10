# Fruxa Studio

Mobile-friendly Hindi multi-speaker voice studio. The active development branch is `fruxa-own-voice-engine-lab`.

## Product rules

- Google sign-in; Gmail addresses only.
- Interim Free limit: **2 minutes total per browser profile (lifetime)** while reliable physical-device-wide quota enforcement is unresolved. This is deliberately lower than the planned 5-minute allowance. The counter is shared across accounts only when they use the same persistent browser-profile token; separate browsers/profiles currently receive different tokens. This is **not** physical-device-wide enforcement. A normal website cannot reliably read a universal hardware ID across browsers; do not describe this as device-wide protection.
- After a reliable, privacy-reviewed physical-device binding solution is implemented, the Free allowance can be reviewed for a return to 5 minutes per physical device.
- Basic: ₹100/month, 60 minutes per billing month.
- Premium: ₹200/month, 140 minutes per billing month.
- Image Upscaler is excluded from Free and reserved for Basic/Premium after the model is selected and tested.
- All plans use the same 22 prepared reference voices and core voice features.
- Natural voice baseline: exaggeration 0.35, CFG/Pace 0.5, temperature 0.1, random seed 4.
- Global application compute pause target: **$25 USD per UTC month**, retaining the intended $5 USD buffer from the $30 credit target. This is not a provider-side hard cap.

## Current implementation status

- The static frontend now uses Supabase Google OAuth rather than a localStorage username/password mock. Legacy Fish Audio, browser-token backup, canvas-upscaler and Hugging Face Space prototype files have been removed from this working branch.
- `/api/config` returns only the public Supabase URL and anon key from server environment variables.
- `/api/me` validates the Supabase access token and reads the user's plan and usage through RLS-protected queries.
- `/api/tts` is deliberately fail-closed. It does not accept scripts or invoke Modal until privacy, cost reservation, and private delivery safeguards are implemented.
- The Supabase migration is stored in `supabase/migrations/` but has NOT been applied to the hosted project.
- No payment method, paid service, Modal GPU, production deployment, or live database has been touched by these code changes.

## Required Vercel environment variables

Set these in the Vercel project only after an authorized account owner reviews the setup:
- `SUPABASE_URL`: project URL.
- `SUPABASE_ANON_KEY`: public anon/publishable key. It is returned to the browser by `/api/config`.
- Never add `SUPABASE_SERVICE_ROLE_KEY`, Modal tokens, or other secrets to browser code or Git.

## Required Supabase setup

1. An authorized project owner configures Google as an Auth provider and the correct OAuth redirect URLs.
2. Review and apply `supabase/migrations/20261210_fruxa_core.sql` to the intended project.
3. Confirm RLS policies and the Gmail-only rule. The frontend and API both reject non-Gmail identities, but the provider should also be configured to the intended audience.

## Deliberate blockers

1. Modal Function inputs/outputs may be retained under the provider's documented policy. The current worker receives the script as a Function argument, which conflicts with the no-script-retention requirement. Do not send real scripts to it until a privacy-safe transport is designed and reviewed.
2. The $25 USD application ledger is not a provider hard cap. Verify provider-side spend controls and actual billing before any GPU run.
3. The actual Hindi model, all 22 voice likenesses, Hindi pronunciation, emotion support, speed, and cost still need real GPU audio tests.
4. The current model worker prototype handles a single reference voice per invocation. Multi-speaker orchestration and private combined-audio delivery are not yet implemented.
5. The AI Image Upscaler model, license, hardware needs, and compute cost have not been selected or tested. The previous canvas resize/sharpen code was not an AI upscaler and is no longer loaded by the new frontend.
6. No checkout or subscription payment flow is implemented. Do not collect payment details in this repository.

## Local checks

```bash
python -m py_compile fruxa_api_shared.py api/config.py api/me.py api/tts.py modal-backend/worker.py
python -c "import api.config, api.me, api.tts"
python -m unittest discover -s modal-backend/tests -v
python -m unittest discover -s tests -v
python tests/check_frontend.py
```

These checks do not run a GPU, connect to production services, or deploy the website.

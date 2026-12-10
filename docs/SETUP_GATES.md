# Fruxa Studio — setup gates

This is a code/setup checklist for the isolated working branch. Nothing in this file authorizes a production deployment, GPU run, payment-method change, or hosted database mutation.

## Product configuration

- Free: 5 minutes total per account (lifetime), no image upscaler.
- Basic: ₹100/month, 60 minutes per billing month, image upscaler enabled.
- Premium: ₹200/month, 140 minutes per billing month, image upscaler enabled.
- All plans use the same 22 prepared reference voices and the same voice-generation features.
- Natural baseline: exaggeration 0.35, CFG/Pace 0.5, temperature 0.1, random seed 4.
- Global application pause target: $25 USD of monthly Modal compute usage. Keep the remaining $5 USD of the $30 credit target as a buffer.
- Do not treat the application pause as a provider-side hard spending cap.

## External setup that still requires an authorized account owner

1. Review Supabase's current Google OAuth setup, configure the Google provider, and allow only the intended Google account audience. The browser code must use the Supabase publishable/anon key only; never put the service-role key in frontend code.
2. Review and apply the SQL migration to the intended Supabase project only after an adult account owner reviews the schema and policies. The migration in this repository has not been applied.
3. Configure server-only Vercel environment variables after the backend API is implemented and reviewed. Never paste credentials into chat or commit them to GitHub.
4. Create a Modal proxy token for the backend service only after the privacy and cost gates below are resolved. Keep it out of the browser and GitHub.
5. Verify Modal's current provider-side budget behavior and billing protections. The $25 application ledger cannot guarantee that provider charges will never exceed $25.
6. Run a short, explicitly approved GPU benchmark only after billing is reviewed. Measure actual billed GPU + CPU + memory cost, cold-start/model-download behavior, audio seconds per wall-clock second, and all non-compute charges.
7. Use the benchmark to set a conservative maximum job reservation. Until this exists, generation must remain disabled.
8. Test Shima first, then all 22 reference voices individually. Do not advertise voice quality or named-emotion support before listening to the generated outputs.
9. Select and license-review a self-hosted image-upscaling model. The old canvas resize/sharpen prototype has been removed; do not call the feature an AI upscaler until a real model is integrated and tested.
10. Build and test private audio delivery, authorization, expiry, and automatic file deletion before users can download generated audio.

## Privacy blocker

Modal's published security documentation says Function inputs and outputs may be retained for up to 7 days. The current Modal worker accepts the full script as a Function input. This conflicts with the project's no-script-retention requirement. Do not use real user scripts or deploy the worker until the request architecture is changed to a retention-compatible path, or the owner knowingly revises the privacy requirement after reviewing the provider terms.

## Current code state

The working branch now contains a Google OAuth frontend shell, Gmail/Google identity checks, server-side Supabase config delivery, an authenticated account-usage endpoint, security headers, and a disabled-by-default generation endpoint. The script editor does not persist scripts to localStorage or send them to the server. Speaker voice selections are held only in page memory. Old browser password login, Fish Audio key handling, GitHub-token backup, browser voice-cloning prototype, canvas upscaler, and Hugging Face Space prototype files were removed from this branch.

The UI and API are not live yet. Google OAuth provider setup, Vercel environment variables, SQL migration application, Modal privacy-safe request design, cost benchmark, multi-speaker orchestration, emotion validation, AI upscaler model, and private audio delivery remain pending. Keep the production site untouched until the owner has reviewed and explicitly approved deployment.

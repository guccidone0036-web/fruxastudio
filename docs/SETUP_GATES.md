# Fruxa Studio — setup gates

This is a code/setup checklist for the isolated working branch. Nothing in this file authorizes a production deployment, GPU run, payment-method change, or hosted database mutation.

## Product configuration

- Interim Free product limit: **2 minutes lifetime per browser profile**, shared across accounts in that same profile; no image upscaler. This is intentionally reduced from the planned 5 minutes while physical-device-wide quota enforcement is unresolved.
- Current implementation limitation: the shared counter is keyed by a persistent browser-profile token. Separate browsers/profiles currently get separate tokens, so this does **not** yet enforce one quota across a physical device. Do not claim device-wide enforcement. After a reliable, privacy-reviewed device-binding approach is implemented, the Free allowance can be reviewed for a return to 5 minutes per physical device.
- Basic: ₹100/month, 60 minutes per billing month, image upscaler enabled.
- Premium: ₹200/month, 140 minutes per billing month, image upscaler enabled.
- All plans use the same 22 prepared reference voices and the same voice-generation features.
- Natural baseline: exaggeration 0.35, CFG/Pace 0.5, temperature 0.1, random seed 4.
- Global application pause target: $25 USD of monthly Modal compute usage. Keep the remaining $5 USD of the $30 credit target as a buffer.
- Do not treat the application pause as a provider-side hard spending cap.

## External setup that still requires an authorized account owner

1. Review Supabase's current Google OAuth setup, configure the Google provider, and allow only the intended Google account audience. Set `FRUXA_OWNER_EMAIL` to the one approved owner Gmail. The browser code must use the Supabase publishable/anon key only; never put the service-role key in frontend code.
2. Review and apply the SQL migration to the intended Supabase project only after an adult account owner reviews the schema and policies. The migration in this repository has not been applied.
3. Configure server-only Vercel environment variables: `SUPABASE_URL`, `SUPABASE_ANON_KEY`, `SUPABASE_SERVICE_ROLE_KEY`, and `FRUXA_OWNER_EMAIL`. Never paste credentials into chat or commit them to GitHub.
4. Create a Modal proxy token for the backend service only after the privacy and cost gates below are resolved. Keep it out of the browser and GitHub.
5. The account owner/guardian must configure Modal's provider-side Workspace budget to **$25 USD** before any deployment. Modal documents Workspace budgets as a hard outer cap. Keep the $30 included-credit plan's remaining $5 unused. The Fruxa worker separately checks `Workspace.billing.summary().metered_cost` against $25 before model load and before every text chunk; a scheduled monitor checks every minute. Billing data can be delayed by minutes, so the app-side check is only a secondary guard and must never replace the provider-side $25 Workspace budget.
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


## Owner dashboard and automatic billing pause

- Owner access is selected only by server-side `FRUXA_OWNER_EMAIL`; never hardcode an owner email in browser code.
- Owner dashboard reports total accounts, users active in the last 30 days, per-account generated audio duration, and all-user total generated duration from succeeded generation-job records.
- Modal scheduled billing monitor checks current-cycle `metered_cost` every minute and pauses at **$25 USD**. The worker also checks `metered_cost` before model load and before each text chunk; an unreadable billing summary pauses generation fail-closed. The owner/guardian must also set Modal's own Workspace budget to $25 USD, which Modal documents as the hard outer cap. Modal billing data may be delayed by minutes, so app polling alone cannot guarantee an exact cutoff.
- If Gmail OAuth sender credentials are configured in Modal Secrets, a one-time alert is sent to `FRUXA_OWNER_EMAIL`. Secret names: `FRUXA_OWNER_EMAIL`, `GOOGLE_OAUTH_CLIENT_ID`, `GOOGLE_OAUTH_CLIENT_SECRET`, `GMAIL_REFRESH_TOKEN`, `SUPABASE_URL`, and `SUPABASE_SERVICE_ROLE_KEY`. The Gmail refresh token must have Gmail send permission and be managed by the adult account owner.
- This application guard does not stop unrelated Modal apps and cannot eliminate billing-report delays or non-compute charges. Configure Modal's provider-side Workspace spend limit first.

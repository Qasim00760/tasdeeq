# Deploy Tasdeeq as a free personal demo

Use **Supabase → Render → Vercel**, in that order. Start from [main](https://github.com/Qasim00760/tasdeeq) after [Verify](https://github.com/Qasim00760/tasdeeq/actions/workflows/verify.yml) passes. No local Docker installation, paid worker, external queue, model key or manual seed import is required. Hosting exposes a public fictional-data demo. Repository visibility is separate from workspace and document access. Use fictional invoices only. Keep secrets in your password manager and Render. Never put them in Git, a browser build variable, a URL you share or a chat.

### Limits checked on 21 December 2026

| Plan | What matters for this demo |
|---|---|
| [Supabase Free](https://supabase.com/pricing) | Two active projects, 500 MB database per project, 1 GB file storage, 5 GB uncached and 5 GB cached egress, 50,000 monthly active users. Inactive projects pause after one week. Restore from the dashboard before testing again. |
| [Render Free](https://render.com/docs/free) | One [0.1 CPU, 512 MB](https://render.com/docs/compute-plans) web instance shares the workspace's 750 free hours per month. After 15 minutes without incoming traffic it sleeps. Waking can take around a minute. Jobs, retries and cleanup wait while asleep. Files on the local disk disappear on restart. Hobby includes [5 GB outbound](https://render.com/docs/outbound-bandwidth) and [500 Starter pipeline minutes](https://render.com/docs/build-pipeline) monthly. A linked payment method can incur overages. Check Billing and set a pipeline spend limit. |
| [Vercel Hobby](https://vercel.com/docs/plans/hobby) | First 100 GB of fast transfer included. [Personal or non-commercial use only](https://vercel.com/legal/terms). Recheck eligibility before any client or business use. |

Review the price estimate before creating anything. Stop if a paid plan or add-on is selected. These services have separate quotas. No guarantee of uninterrupted availability or zero fees for optional providers.

## 1. Supabase

1. Open the [dashboard](https://supabase.com/dashboard) → **New project**. Choose your **Free** organization, name it **tasdeeq**, choose a nearby region and generate a strong database password. Save that password privately. Choose **Create new project** and wait until ready. Use a fresh dedicated project because migrations create tables in the public schema.
2. Open **Connect → Connection String → Session pooler → URI**. Choose port **5432**. Copy the entire URI, including the literal `[YOUR-PASSWORD]` placeholder. The username includes the project reference. Keep the original scheme. The app inserts the separate password, selects psycopg and requires TLS for Supabase pooler hosts. See [connection methods](https://supabase.com/docs/guides/database/connecting-to-postgres).
3. In **Connect** copy the project URL, the HTTPS address ending in `.supabase.co`. It must have no path, no trailing slash and no `/rest/v1`. In **Project Settings → API Keys → Secret keys** create a server key if needed and copy its value privately. Use the [secret key](https://supabase.com/docs/guides/getting-started/api-keys) beginning with `sb_secret_`. A publishable or anon key cannot do this job.
4. Choose **Storage → Buckets → New bucket**, name it **invoices**, leave **Public bucket** off, set a 10 MB limit and allow `application/pdf`, `image/jpeg` and `image/png`. Click **Create bucket**. Check that it is [private](https://supabase.com/docs/guides/storage/buckets/creating-buckets). Do not add anonymous access policies.
5. For password login, open **Authentication → Sign In / Providers → Email** and enable email authentication. Turn off public sign-ups if you are provisioning members yourself. Choose **Authentication → Users → Add user → Create new user**. Enter your own email, choose a separate sign-in password and confirm the account. Copy its **User UID** for step 2.5. Skip this step for a demo-only installation. Login URLs are set in step 3 once the site's domain exists.

**Expected** — one project, an empty private bucket, and optionally a confirmed Auth user. Leave the application tables for Render to create.

## 2. Render

1. Open [Render](https://dashboard.render.com/) → **New → Blueprint**. Connect GitHub, allowing just **Qasim00760/tasdeeq**. Select that repository, enter **tasdeeq** as the Blueprint name, branch **main**, file **render.yaml**. Choose **Connect** or **Next**. Inspect the [Blueprint](https://render.com/docs/infrastructure-as-code) plan. It must show one **Free Docker web service**, **tasdeeq-api**, with no paid worker, database or disk. The Dockerfile starts both processes. Leave its command unchanged.
2. Paste these four values into the corresponding **Blueprint environment variable** fields. Do not add surrounding quotes.

| Name | Copy from |
|---|---|
| `DATABASE_URL` | Supabase **Connect → Session pooler → URI** from step 1.2, unchanged with the placeholder |
| `DATABASE_PASSWORD` | Raw database password saved in step 1.1, including special characters, with no URL encoding |
| `SUPABASE_URL` | Supabase project URL from step 1.3 |
| `SUPABASE_SERVICE_ROLE_KEY` | Supabase server secret from step 1.3 |

3. Click **Deploy Blueprint**. In **Blueprint → Settings** set **Auto Sync → No** if you want manual configuration changes only. The service's automatic Git deploys are already off. In **tasdeeq-api → Logs**, wait for **Worker ready** and **Application startup complete**. Startup runs `alembic upgrade head` before starting the API and worker. On failure, check the Session pooler credentials in **Environment** and redeploy. Never delete existing tables to retry a migration.
4. Open the service's HTTPS URL with `/api/v1/health` appended. Expect `{"ok":true}`. Save just the HTTPS origin, without a slash or path, for Vercel. In **Supabase → SQL Editor → New query**, run `select version_num from public.alembic_version;`. Expect the migration head in the deployed revision (branch head `005`; verify the actual running release). Health verifies PostgreSQL connectivity. Private file access and the worker need the demo test below.
5. For a named account, open [bootstrap_admin.sql](../scripts/bootstrap_admin.sql), click **Copy raw file** and paste it into another Supabase **SQL Editor → New query**. Replace only `REPLACE_WITH_USER_UUID` with the confirmed admin UID from step 1.5. Keep the single quotes. Click **Run**. Expect success. This creates **My workspace** and one admin membership. Repeating it for that user leaves the existing membership alone. Do this only for the first administrator.

### Render values supplied automatically

| Name | Source and destination |
|---|---|
| `FILE_SIGNING_SECRET` | [Generated by Render](https://render.com/docs/blueprint-spec) inside the service. Keep it private and stable. |
| `STORAGE_BUCKET` | Blueprint sets `invoices`, matching step 1.4. |
| `LOCAL_FILES` | Blueprint sets `false` so files persist in private Storage. |
| `PROVIDER` | Blueprint sets `fake` for recorded readings of the bundled examples. |
| `DAILY_REQUESTS` | Blueprint sets `40` per organization per rolling 24 hours for live providers, including retries. This is not a global spending cap. |
| `PORT` | Render supplies it automatically. The supervisor binds to it on all interfaces. |

## 3. Vercel

1. Open [Vercel](https://vercel.com/new) using a **Hobby** account → **Add New → Project → Import Git Repository**. Connect GitHub and allow only **Qasim00760/tasdeeq**. Click **Import**. Choose **Vite**, branch **main**, root **./**, Node **24.x**, install **npm ci**, build **npm run build**, output **dist**. The included vercel.json configures the build and headers.
2. Expand **Environment Variables**. Add the single public variable `VITE_API_URL` for **Production**. Paste the Render HTTPS origin saved in step 2.4. Do not include `/api/v1` or a final slash. The frontend adds that path. [Vite exposes these variables](https://vercel.com/docs/frameworks/frontend/vite) in the browser. Click **Deploy**. Expect **Ready**. Copy the stable **Production** domain from **Project → Settings → Domains**, including `https://`. Avoid the temporary preview URL.
3. Set CORS. Return to **Render → tasdeeq-api → Environment → Edit → Add Environment Variable**. Name it `FRONTEND_URL` and paste that Vercel production origin, no trailing slash or path. Click **Save and deploy** and wait for health to recover. Until this change the API allows only the local development frontend. A change to `VITE_API_URL` requires a Vercel rebuild.
4. Set login URLs. Open **Supabase → Authentication → URL Configuration**. Set **Site URL** to the same production origin. Under **Redirect URLs → Add URL**, enter that origin with a final `/`. Save changes. Add `http://localhost:5173/` only for local testing. Avoid wildcards. The app uses server-side email/password login. It has no OAuth callback route. [Supabase URL configuration](https://supabase.com/docs/guides/auth/redirect-urls) controls email links separately from API CORS.
5. Open the production site in a private browser window. Click **Enter as Clerk**. Expect three fictional invoices, three suppliers and one purchase order in a one-hour workspace. **Invoices → Subtotal error** sends a fourth PDF through the worker. Open **INV-202** when it shows **Needs review**. Inspect the PDF, change **Subtotal** from **870** to **840**, press **Ctrl+Enter** and expect **Ready for approval**. Click **Switch to Approver → INV-202**, enter a **Decision comment**, then **Approve**. In **Invoices**, select it → **Export selected**. Expect **invoices.xlsx** and an **Exported** event in **History**. Check the **invoices** bucket for private objects. No Gemini call occurs in this mode.
6. For real login, open a separate browser profile → **Sign in** with the confirmed user from step 1.5. Expect **Settings → Workspace members**. Create separate confirmed clerk and approver users in Supabase. For each, paste the UID into **Supabase user ID**, enter a name, select the role and click **Save member**. The permanent workspace starts empty.

## Optional server settings

Keep the recorded public demo separate from an explicitly configured private pilot. Public workspaces always use recorded examples. To enable them later use **Render → tasdeeq-api → Environment → Edit**, then **Save and deploy**. A Blueprint sync can reset values managed in render.yaml. Update the corresponding non-secret settings there if you switch modes permanently.

| Name | Where the value comes from |
|---|---|
| `PRIVATE_PROVIDER` | Set `fake` for a recorded-only private workspace or `local` for the narrowly scoped private pilot; `gemini` without verified external-processing terms accepts only bundled fictional samples. Leave `PROVIDER=fake` so a rollback to an older release keeps the public demo offline from Gemini. |
| `GEMINI_API_KEY` | [Google AI Studio → API keys](https://aistudio.google.com/apikey), for an authorized project. Check quota and data handling first. |
| `GEMINI_MODEL` | Exact supported model ID from the chosen project's model list. Check availability before enabling private processing. |
| `FALLBACK_URL` | Full HTTPS chat completions endpoint from your optional multimodal provider's documentation. |
| `FALLBACK_API_KEY` | Server token from that same provider's API key dashboard. |
| `FALLBACK_MODEL` | Multimodal model ID from that provider. Set all three fallback fields together or omit them all. |
| `WEBHOOK_SECRET` | Generate a separate random shared secret with a password manager and configure the same value on the authorized receiving server. Set its endpoint in the app's admin settings. |

After deploying, sign in again as an admin and open **Settings → Test Gemini**. This sends only the bundled fictional PDF to Google, uses one request from the workspace allowance and checks for INV-201. A signed-in clerk can process uploads. Use fictional data and check the provider's data terms first. Public demo uploads use recorded results even on retries. To turn off live processing set `PRIVATE_PROVIDER=fake` and redeploy.

If the site opens but requests fail, check both origins, wake Render through its health URL and verify Supabase is active. If demo creation fails, check the private bucket name, service key and Render logs. Do not share logs containing credentials. Back up database and private files before future migrations. The initial migration is forward-only.


## Railway alternative (personal sample demo)

If Render requires a card, a Railway GitHub service can instead build the same
Dockerfile from the approved `main` branch. In the Railway project's service
Variables tab supply the four Supabase server settings in section 2, plus
`LOCAL_FILES=false`, `STORAGE_BUCKET=invoices`, `PROVIDER=fake`,
`PRIVATE_PROVIDER=fake` for a recorded-only demo, and a stable random
`FILE_SIGNING_SECRET`. Use its generated HTTPS networking domain as the Vercel
`VITE_API_URL`; use the Vercel domain for Railway's `FRONTEND_URL`. Check health,
worker startup, browser sample and current migration head as above.

[Railway Free](https://docs.railway.com/pricing/free-plan) includes $5 of
metered usage per billing cycle and does not require a card as of 27 December
2026. Outbound database polling can prevent serverless sleep; the current
worker polls every second when idle. Check **Usage** and service **Metrics** for
actual cycle spend, reset and idle memory/CPU/network traffic; do not promise
unlimited free operation. Vercel Hobby permits personal non-commercial use,
not running customer financial workflows. No purchase or upgrade is required
for a personal fictional-data demonstration. Plan for a compliant independently
funded environment before customer use, and verify both database and original
file recovery as described in [production readiness](production-readiness.md).

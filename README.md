# Tasdeeq • invoice processing

**[Deployment guide](docs/deployment.md)** — Supabase, one free Render service and Vercel. The local demo works with the supplied sample PDFs and a PostgreSQL database. No model key is needed for that path.

A clerk needs to know why an invoice is held, whether the supplier changed its bank details, and what was already billed against the order. This application keeps those decisions in Python. The document reader can only return a transcription.

![Reviewing a sample discrepancy](public/review.png)

## What you can do

- Upload mixed PDFs and images, follow the worker, review page evidence and correct amounts or lines.
- Check required fields, arithmetic, duplicates, account changes, tax and QR values. Match ordered and previously billed quantities; the private financial pilot additionally checks independently recorded receipts.
- Require independent sign-off, optionally by two people. Review changes and export approved records as Excel, CSV, JSON or a signed webhook.
- Import suppliers and purchase orders with CSV templates. Configure rules with effective dates, roles and delivery.
- Compare the measured Gemini results with a simple text baseline in Quality.

![Sample workspace overview](public/overview.png)

## Measured results

`gemini-3.5-flash-lite` read 72 held-out synthetic invoices from three layouts. The score covers ten key fields: invoice number, issue and due dates, supplier, tax number, IBAN, currency, subtotal, tax amount and total.

| Invoices | Fields read correctly |
|---|---|
| All | 95.6% (674/705) |
| English | 100.0% (235/235) |
| Bilingual | 99.6% (234/235) |
| Arabic | 87.2% (205/235) |

Known weaknesses: Arabic invoice numbers were correct in 13 of 23 cases, often because the Arabic zero is printed as a small dot. On the cached synthetic evaluation, 10 of 59 cases with a transcription error or planted issue reached readiness, versus 21 of 59 before the evidence and duplicate controls; readiness is not approval. A person still needs to review every financial invoice. These documents are synthetic and real invoices may score differently. See the [full report](docs/evaluation.md).

## Windows 11 without Docker

Use 64-bit Python 3.12, Node.js 24 with npm, Git and PowerShell. Install them from their official Windows installers, enable Python's launcher and reopen PowerShell. Use a short path like `C:\work`. The Linux procedure was exercised with local Postgres; the Windows CI job exercises the native local database variant, with results tracked in PROGRESS.md. A Windows 11 desktop using hosted Supabase and its Auth/Storage is a separate verification.

1. Sign in to GitHub as an authorized user. Run `git clone https://github.com/Qasim00760/tasdeeq.git` and `Set-Location .\tasdeeq`. Run commands from the directory containing `alembic.ini`. Expect the project README and that file in the cloned directory.
2. In the Supabase dashboard create a **new Free project**. Save its database password in your password manager. In Storage → Buckets → New bucket create `invoices`, leave public access off and allow PDF, JPEG and PNG up to 10 MB. In **Connect → Session pooler** copy the Postgres URI on port 5432. Leave the password placeholder in place. The app configures the driver and TLS for the Supabase pooler. In Project Settings copy the project URL and under API Keys copy the server secret key. Keep them private.
3. Run the following commands. If PowerShell prevents npm scripts use `npm.cmd` as shown. Activation is unnecessary.

```powershell
py -3.12 -m venv .venv
$env:Path = "$PWD\.venv\Scripts;$env:Path"
python -m pip install -r requirements-dev.txt
npm.cmd ci
Copy-Item .env.example .env
notepad .env
```

4. In `.env` set `DATABASE_URL` to the copied URI, `DATABASE_PASSWORD` to the raw database password in single quotes, `SUPABASE_URL` to the project URL without a trailing slash and `SUPABASE_SERVICE_ROLE_KEY` to the server secret. Keep `LOCAL_FILES=false` and `PROVIDER=fake`. Save UTF-8 and close the editor. Expect a local .venv folder, installed packages and a private .env. Run `git check-ignore .env` and expect `.env`. The name of the secret variable also supports legacy service-role JWTs.
5. In this terminal start the API and worker together. The supervisor applies migrations and listens on port 8000. Expect `Worker ready` and `Application startup complete`. For local-only binding use the three-process variant below.

```powershell
python -m app.serve
```

6. In another PowerShell terminal in the project directory run `npm.cmd run dev`. Open [localhost:5173](http://localhost:5173) and choose **Enter as Clerk**. Click **Invoices → Subtotal error**, open INV-202 and compare the printed subtotal with the editable field. Enter `840` and press Ctrl+Enter. Switch to Approver, open INV-202, enter a comment and approve. In Invoices select its checkbox and export. [OpenAPI](http://localhost:8000/docs) is served by FastAPI.
7. Stop both terminals with Ctrl+C. To use real workspace roles, in Supabase Authentication → Users → Add user create and confirm an admin, clerk and approver. Copy the admin UUID. Run `.\.venv\Scripts\python.exe -m scripts.bootstrap "My workspace" ADMIN_UUID` once, substituting the copied ID. Sign in as that administrator and add the remaining UUIDs in Settings. The demo roles only work inside an expiring workspace.

**Local alternative (no Supabase account needed)** — skip step 2, install PostgreSQL 17+ locally from its official installer, start the database service, and create an empty database named `invoices` in pgAdmin or psql. In step 4 use `DATABASE_URL=postgresql+psycopg://postgres@127.0.0.1/invoices` (replace postgres with your database login), supply its password in `DATABASE_PASSWORD` (empty only if your disposable, local-only database uses trusted connections), set `LOCAL_FILES=true` and keep `PROVIDER=fake`. Leave Supabase values empty. This supports the demo and development tests. Supabase password login requires Supabase. For individual processes run `alembic upgrade head` once, then `python -m uvicorn app.main:app --no-access-log`, `python -m app.worker` and `npm.cmd run dev` in separate terminals with the virtual environment on PATH.

### Environment variables

| Variable | Meaning |
|---|---|
| DATABASE_URL | Required private PostgreSQL URI, including Supabase Session pooler URIs |
| DATABASE_PASSWORD | Raw password to override the URI placeholder, omitted for local trusted connections |
| SUPABASE_URL, SUPABASE_SERVICE_ROLE_KEY | Auth and private Storage access on the server |
| STORAGE_BUCKET, LOCAL_FILES | Private invoices bucket or local development storage |
| FRONTEND_URL | Exact allowed origin, default http://localhost:5173 |
| VITE_API_URL | Public API origin only. Omit for the Vite development proxy |
| PROVIDER | Default for permanent workspaces. Keep `fake` for recorded PDFs. Public demos always use recorded results. |
| PRIVATE_PROVIDER | Set `gemini` on the server to enable live processing only in signed-in workspaces. Overrides PROVIDER. |
| GEMINI_API_KEY, GEMINI_MODEL | Server secret and model name, default `gemini-3.5-flash-lite` |
| FALLBACK_URL, FALLBACK_API_KEY, FALLBACK_MODEL | Optional trusted HTTPS multimodal chat completions endpoint. Configure all three or leave blank |
| DAILY_REQUESTS | Per-organization rolling 24-hour provider call allowance, default 40 including retries |
| FILE_SIGNING_SECRET | Shared random signing key for multiple API processes. Otherwise generated at startup |
| WEBHOOK_SECRET | High-entropy HMAC secret shared only with the receiving service |
| PORT | API supervisor port, default 8000 |

## Architecture

```mermaid
flowchart TD
  User[React review desk] --> API[FastAPI]
  API --> Auth[Supabase Auth]
  API --> Store[Private documents]
  API --> DB[(Postgres)]
  DB --> Worker[Leased Python worker]
  Store --> Worker
  Worker --> Reader[Gemini or selected reader]
  Reader --> Schema[Strict observations]
  Schema --> Rules[Checks and PO matching]
  API --> Rules
  Rules --> DB
  Worker --> Receiver[Signed webhook]
```

## Verification and evaluation

Use a **disposable, empty test database**, separate from workspaces with real invoices. Stop other workers. Tests claim jobs from the whole connected queue. In a new PowerShell window put the virtual environment on PATH as above. Set `$env:DATABASE_URL` to the disposable database URI locally. On Linux use `source .venv/bin/activate`, `export` for the same settings, and `npm` or `npx` instead of their .cmd counterparts.

```powershell
$env:LOCAL_FILES = "true"
$env:PROVIDER = "fake"
alembic upgrade head
npx.cmd playwright install chromium
ruff check .
mypy app
python -m pytest -q
npm.cmd run lint
npm.cmd test
npm.cmd run build
npm.cmd run e2e
python -m scripts.verify_secrets
pip-audit --local
npm.cmd audit --audit-level=high
python -m scripts.evaluate --refresh
```

The last command generates 288 fictional documents and ground truth in `.local/dataset-v3`, scores three held-out layouts and updates both [the report](docs/evaluation.md) and `public/quality.json`. Rebuild static hosting after a new report. **[Measured PDF text baseline by language, layout and format](docs/baseline.md)** on 72 test documents recovered 19/69 invoice numbers and 18/69 totals. Arabic totals were 0/23. These two counts concern the baseline only. The Gemini run is complete at 72 of 72 responses. Data is synthetic.

For live validation, confirm quota and data handling first. Run `notepad .env` in the cloned folder. Copy your server key from Google AI Studio → API keys into `GEMINI_API_KEY` and set `GEMINI_MODEL` to a model enabled for your project. Save and close. Keep `PROVIDER=fake` for the recorded demo. The evaluation uses the key directly. Print `public/samples/clean.pdf`, photograph it without people or private information and save the photo at `.local/phone.jpg`. Run `python -m scripts.live_smoke .local/phone.jpg` to send five sample documents, including the instruction test. Results are in `.local/live-smoke.json`. Run `python -m scripts.evaluate --live` to score the 72 held-out cases. Expect a summary with the cached test count. Only 72 of 72 indicates a complete run. Open `docs/evaluation.md` to review the scores. Rerun the same command to resume from `evaluation/responses`, which is committed so the report can be reproduced without a key. The same run is available on GitHub: add the repository secret `GEMINI_API_KEY`, then open **Actions → Evaluate Gemini → Run workflow**. It saves its results to the main branch. Evaluation and smoke commands use the key directly and do not consume the web app's database quota counter. Use `PRIVATE_PROVIDER=gemini` and restart both server processes for private synthetic sample processing only. Public demos always use the recorded provider. Do not send confidential invoices to an external reader without verified data-processing arrangements; see the [private pilot limits](docs/production-readiness.md).

## Limitations

- Recorded mode accepts exact sample bytes. Other valid files enter Failed with a reason. The seeded examples always use synthetic records. The private local reader can propose provisional OCR values, but matched-format testing shows weak image-only accuracy; manual entry/rescan and independent review are required. OCR and layout generalization require real evaluation.
- Account formats and rates are screening defaults. [Decision notes](docs/decisions.md) explain the country assumptions. QR comparison makes no authenticity or compliance assertion.
- The free-host arrangement is for a small demonstration. Review [security](docs/security.md), [architecture](docs/architecture.md) and [deployment](docs/deployment.md) before use. The current distribution has no commercial license grant. Check [PyMuPDF licensing](https://pymupdf.readthedocs.io/en/latest/about.html) before redistribution or hosting.
- [Progress and acceptance evidence](PROGRESS.md) lists outstanding verification. See also the [90-second walkthrough](docs/demo-script.md) and [portfolio wording](docs/portfolio.md).

## Not included

Supplier payments, bank integration, submission to tax authorities, live SAP, Odoo or QuickBooks connectors, email inbox import, a mobile app, billing and model fine-tuning.

Production-readiness findings and next steps: [review](docs/production-readiness.md).

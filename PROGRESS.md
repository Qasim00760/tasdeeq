# Implementation log

Source copied verbatim from the supplied Pasted text.txt. The original workspace started empty.
All eight implementation stages have local commits. See the private repository handoff below. No cloud credentials configured.

## Stage 1

Postgres migration applied to an empty local PostgreSQL 19 database. Session issuance, revocation and DB audit guard tested (2 pytest passes), money formatting tested (1 Vitest pass). React/Vite scaffold and CI defined. Live Supabase Auth and hosted CI unrun. Next upload and worker.

## Stage 2

Uploads, private storage adapter, signed and session-bound files, strict provider schema, durable worker and invoice details implemented. Five pytest passes on PostgreSQL including a process exiting after claim, forced lease expiry, restart with one invoice, cross-org denial and valid file retrieval. Tested with recorded synthetic PDFs only. Gemini and fallback live calls unrun. Next deterministic checks.

## Stage 3

Deterministic rules, editable review, text highlights, audit history and version conflicts. PostgreSQL pytest 27 passed, including section 6 positive and negative pairs, special tax and credit cases, correction, stale version, duplicate and an instruction-bearing recorded sample. Live model prompt injection resistance remains unverified. Next PO matching and approvals.

## Stage 4

CSV catalog, two-way PO suggestions and comparison, locked recheck and role-based approvals. PostgreSQL 29 tests passed. Concurrent tasks yielded one approval and one overbilling block. Found and fixed double-counting on edit by releasing prior allocation in the same transaction. Frontend build and lint passed. Next exports, settings and overview.

## Stage 5

Built exports, delivery queue, overview, settings and memberships. 36 pytest passes, including Excel workbook readback, CSV injection, idempotent downloads, private address rejection, export lock, overview and settings. UI build, lint and mypy passed. External delivery not exercised. Next synthetic benchmark and Quality.

## Stage 6

Generated 288 documents in 12 layouts (216 development, 72 unseen-layout test). Field baseline scored invoice number 19/69, total 18/69, Arabic total 0/23. Repeated report from generated files and verified both digests. Tested planted outcomes and decoded actual synthetic QR images. Fixed missing Arabic digit glyphs before final generation. No live responses or real-model estimates. Next demo isolation and browser checks.

## Stage 7

One-hour demo workspaces, seeded synthetic documents, sample uploads, landing screenshot and responsive interface. 44 pytest passes including cleanup and provider contract tests with controlled HTTP responses. First axe pass caught unfocusable overflow areas, now corrected. Fixed mobile ledger layout and waited for session restoration in browser tests. Playwright 4 passed in 35.4 s on a fresh local DB with Chromium 158, including 9 screens × 3 widths and keyboard review. Inspected captured screens. No serious/critical axe violations on tested states. Full dataset regeneration produced identical report hashes. Next deployment docs, verification and release.

## Stage 8 · 21 December 2026

Deployment and documentation are present. The release includes a Git bundle and a source tree. Git identity is Muhammad Qasim. No push, external account creation, paid call or deployment was performed.

### Section 14 acceptance ledger

| Item | Status | Evidence |
|---|---|---|
| Fresh clone on Windows without Docker | Not run | Windows x64 CPython 3.12 wheel resolution succeeded in a Linux pip dry run. A separate fresh Linux clone at 3267b30 installed both dependency sets, migrated an empty database and passed the then-current suite. |
| Full section 2 workflow | Passed locally | e2e/flow.spec.ts batch of three PDFs, keyboard correction, separate approver, XLSX download and history using recorded readings. |
| Four files with real AI | Not run | No Gemini key or actual sample phone photo. The opt-in smoke command is in README. |
| Positive and negative section 6 cases | Passed | tests/test_rules.py parameterized pairs, QR and tax exceptions. |
| IBAN, duplicate and overbilling blocks | Passed | tests/test_orders.py and tests/test_rules.py, including human-readable causes. |
| Instruction-bearing invoice | Passed locally | INV-203 reached ready with zero votes. Extra approval fields rejected. Only recorded responses and controlled provider contracts tested. Live-model behavior unverified. |
| Worker restart | Passed | tests/test_read.py exits a separate process after claim, advances lease expiry, restarts and verifies one durable invoice. |
| Organization, role and approval protection | Passed locally | tests/test_read.py, test_demo.py and test_orders.py include file and API denial, cross-tenant writes, version, self-approval, two votes and override reason. Supabase itself untested. |
| Concurrent approvals | Passed | Barrier-synchronized calls for 4 units against a PO for 3 gave one approval, one held invoice and 2 units used. |
| Secret scan | Passed locally | scripts/verify_secrets.py scans reachable Git blobs and built files. No findings. Scanning cannot prove absolute absence. |
| Dependency audit | Passed locally | npm audit returned zero vulnerabilities and pip-audit reported no known vulnerabilities. |
| Local verification and CI | First hosted run passed | See the private repository handoff for the verified revision, additional tests and link to the latest run. |
| Main screens at required widths | Passed | Captured and inspected public, overview, invoices, review, approvals, suppliers, orders, quality and settings at 375, 768 and 1440 px. Mobile ledger and focus issues fixed. |
| Automated accessibility and keyboard | Passed locally | axe WCAG 2.0/2.1 A/AA tags, no serious or critical finding on those states. Review via Tab and Ctrl+Enter. No full manual accessibility certification. |
| Evaluation and Quality | Passed for baseline | Regenerated all 288 files and verified both report digests. tests/test_evaluation.py checks every rendered table entry against JSON. Gemini remains not yet run. |
| No fictitious claims, inert or unfinished UI | Passed on tested paths | Recorded mode identified, public screenshot captured from app, controls exercised in browser tests and source reviewed. Live integrations remain unverified. |

[Local check excerpts](docs/verification.md) include report hashes. The combined server startup was separately run and verified through health, demo creation, private PDF retrieval, upload and worker routing. Docker image build was not run because the local environment has no Docker executable. Webhook transport, optional fallback and Gemini contracts use controlled responses in tests. No request was sent to an external receiver.

### Open problems and next step

1. Run the Windows README procedure against a dedicated Supabase Free project. Validate Auth and private Storage with two organizations. The owner must supply access securely or perform this in their own environment. Never paste secrets into chat.
2. For a genuine provider check use an authorized Gemini free-tier key, plus a phone photo of the printed sample invoice. Follow the smoke and evaluation commands in README. Inspect the live results and update the report, Quality and portfolio together. No model accuracy, cost or latency claim is justified yet.
3. Confirm the latest Verify result before the owner deploys. Check the container on the target host. The free worker sleeps with the service. See docs/deployment.md.
4. Before production, validate country rules, storage retention, service capacity, actual webhook delivery and licensing. The Pakistan STRN pattern is based on official examples rather than an exhaustive format specification.

## Private repository handoff · 21 December 2026

The owner selected [Qasim00760/tasdeeq](https://github.com/Qasim00760/tasdeeq) on main, allowing a snapshot in place of the local commit history. GitHub showed an empty private repository. The first commit, 8173aaa, credits Qasim00760 alone. This handoff supersedes the Stage 8 distribution instructions. No hosting was requested from the implementer.

- Added a Render Blueprint with manual Git deployments, one free Docker service, a generated signing secret and separate database password input. Updated the private Storage read route. Added a SQL Editor admin setup and a [click-by-click guide](docs/deployment.md). The Docker entry point applies migrations before starting FastAPI and the worker.
- Local Linux rerun on PostgreSQL 19 with recorded samples passed Ruff, mypy, 52 pytest, ESLint, 1 Vitest, TypeScript and Vite build, and 5 Playwright tests. Regenerating 288 examples produced no report changes. A local PostgreSQL test using a stand-in auth.users table produced one administrator after two bootstrap executions. Storage request formatting used a controlled response.
- GitHub verification now records the checkout tree and file count and adds a container startup check limited to 512 MB. See the [Verify run on the exact revision](https://github.com/Qasim00760/tasdeeq/actions/workflows/verify.yml) for hosted evidence. Local tests do not establish a remote pass.
- Next step for the owner after a green check is the Supabase, Render and Vercel guide. Live Auth, hosted Storage, CORS on the real domains, Render sleep and capacity, Windows, webhook delivery and Gemini remain unverified.

### Verification and independent review

[Verify #1](https://github.com/Qasim00760/tasdeeq/actions/runs/50777042849) passed for cb7c6be. GitHub checked out all 95 files at the exact local tree d1e08ec664733d533e45e9aef1142eab1ce970bc. The Docker build ran in CI, where the combined service returned a healthy response and logged Worker ready under a 512 MB container limit. This is a startup check, not a load test. The dependency audits and secret scan passed.

Additional local checks after that snapshot found a gap in section 6. Rejecting an invoice and uploading the same bytes again produced neither duplicate block. The new failing regression passed after including rejected invoices in historical comparisons. It also checks that a different organization cannot vote on the invoice and does not inherit the original organization's duplicate flags or PO. Repeated SKU quantities were summed correctly. Section 8 review controls now explain the independent approver requirement and remove repeat voting controls. The API already enforced these restrictions. New Vitest checks cover roles, statuses, blank comments, pending actions and separate voters.

Local rerun passed 54 pytest, 15 Vitest and 5 Playwright tests, both linters, mypy, TypeScript and the build. See [the latest hosted run](https://github.com/Qasim00760/tasdeeq/actions/workflows/verify.yml) for independent verification on the updated tree. The [baseline analysis](docs/baseline.md) documents 19/57 digital and 0/12 eligible simulated image results, with a reproducible breakdown. No held-out tuning or live extraction took place.


## 27 December 2026 · acceptance ledger update (readiness review)

Historical results above apply to their own revisions. The source branch
`readiness-audit-2026-12-26` is reviewed separately from the deployed recorded demo.
[Verify on edbe91ed](https://github.com/Qasim00760/tasdeeq/actions/runs/51986216187)
ran the expanded implementation on GitHub: 102 Python, 15 frontend and 8 browser
tests passed, plus migrations, lint, type checks, build, cached evaluation,
both OCR reports, repository/bundle secret scanning and combined container
startup. The overall run **failed** the dependency audit. Do not deploy that
revision or infer production readiness from the functional pass.

| Original acceptance check (§14) | Current status | Evidence / remaining condition |
|---|---|---|
| Fresh Windows clone, README, no Docker | Passed on Windows Server 2025; Windows 11 desktop / hosted Supabase not run | [Windows CI job](https://github.com/Qasim00760/tasdeeq/actions/runs/52047582736/job/160930766071) installed pinned dependencies on a fresh checkout, initialized native PostgreSQL, started README supervisor and Vite, and passed the mixed upload, keyboard correction, separate approval, XLSX and history workflow without Docker. Hosted Supabase setup remains separate. |
| Full section 2 workflow | Passed, recorded sample | Latest Verify browser flow: mixed upload, keyboard correction, distinct approver, XLSX and history. |
| Fresh real AI: English PDF, Arabic PDF, bilingual scan, actual phone photo | Not run | Prior 72 cached synthetic model responses are not a fresh smoke run. A genuine photo of a printed fictional sample and authorized provider key/usage are needed for scripts.live_smoke. No confidential documents. |
| Section 6 positive and negative checks | Passed for covered rules | Latest Verify tests/test_rules.py; includes arithmetic, tax/QR, evidence and duplicates. This is not coverage of every statutory tax regime. |
| Changed IBAN, duplicate, over-billed PO stopped | Passed | tests/test_rules.py, test_orders.py, test_bank.py and test_finance.py; reasoned blocks and pending bank changes. |
| Invoice containing instructions cannot alter approval | Passed for recorded/contract tests; real-model smoke not run | INV-203 browser flow and provider response schema tests. |
| Restart worker during a job | Passed | tests/test_read.py lease-expiry and process restart; host-scale failover unrun. |
| Organization/API/file isolation, role limits, separate/two approvers | Passed in isolated test DB | tests/test_auth.py, test_read.py, test_orders.py, test_finance.py, test_bank.py; hosted private login and actual Storage isolation still need a two-account dummy test. |
| Concurrent approvals cannot over-consume PO | Passed | tests/test_orders.py race and accumulated SKU quantities; financial matching uses the workspace lock. |
| Secret scan | Passed | Latest Verify repository and bundled-file scan; scanning cannot prove absolute absence. |
| Dependency audit | Failed | Pillow 13.0.0 GHSA-rr9w-vmjp-9cg9; waiting for patched stable release and rerun. No waiver. |
| Local and CI lint, type, unit, integration, E2E | CI functional pass; overall fail | 125 functional tests and build passed in latest Verify. Latest full local DB rerun not performed on this revision. |
| Main screens at 375, 768, 1440 px | Automated pass; manual inspection on earlier revision | Latest browser viewport screenshot/overflow checks; re-inspect changed screens on final deployed revision. |
| Accessibility and keyboard review | Passed for tested states | Latest axe WCAG A/AA serious and critical checks and keyboard workflow; not full accessibility certification. |
| Reproducible evaluation and Quality | Passed, cached model results | Verify regenerates evaluation and static Quality data with no diff; separate local-reader and matched-format artifacts measure fictional data only. |
| No fake number, dead control or unfinished UI | Partial | Tested paths and labeled demo, but untested integrations and final deployed screens prevent a blanket claim. |

The private financial pilot is a separate gate. See
[production-readiness.md](docs/production-readiness.md) for the supported
shadow-workflow boundary, exact/missing/wrong OCR results, permissioned
anonymized invoice validation, independent finance acceptance, privacy,
security and recovery requirements. The supported digital/validated structured
lane still requires witnessed review and reconciliation. Image-only invoices
require manual entry or rescan. No autonomous posting, payment, or regulatory
certification is asserted.


### Recovery and structured profile checkpoint

[Verify on 5c76350](https://github.com/Qasim00760/tasdeeq/actions/runs/52053505040)
passed 105 Python, 15 frontend and 8 browser tests, the native Windows
README workflow, both OCR reports, reproducible cached evaluation, secret
scan and combined container. The new two-part local recovery step completed
in six seconds: database-only restore blocked preview/export; after the
independent original-file copy, one source had zero missing or mismatched
objects, private preview/tenant isolation, approval/audit/PO allocation and
cached XLSX reconciled. Hosted Supabase Auth/Storage recovery is not run.
The Pillow dependency audit remains failed. Structured acceptance is narrowed
to an explicit Saudi standard type/profile, with regression tests for excluded
or ambiguous types, review relabeling, legacy export, and supplier-country
mismatch; CI verification of these additional tests is pending.


Dec 27: [Verify 52071588185](https://github.com/Qasim00760/tasdeeq/actions/runs/52071588185)
on 62c3552 passed 127 Python, 15 frontend and eight browser tests (150 functional
checks), the native Windows README workflow, two-part recovery, both OCR
reports, cached evaluation, secrets and combined container. Only the Pillow
security audit failed. The local geometry-only diagnostic introduced new
critical OCR errors despite higher exact reads, so it was not integrated.
New private-finance workbook snapshots now have a stable batch reference,
actual per-currency totals and counts. Independent reconciliation and legacy
cached bytes are preserved; no posting or payment. New unit and mixed-currency
API/browser regression checks run in Verify.


Dec 27: [Verify 52090902807](https://github.com/Qasim00760/tasdeeq/actions/runs/52090902807)
on 348516c passed 129 Python, 15 frontend and eight browser functional checks,
including mixed-currency batch reconciliation, overlap/legacy cache, plus
recovery, OCR, cached evaluation, secrets and container. Native Windows browser
passed and both Windows retries completed successfully after a transient
cleanup race and runner startup fault. Only Pillow security audit failed.
Migration 005 and bounded demo cleanup now separate housekeeping from invoice
claims, preserve durable retry state, and batch exact storage removals. New
fault-injection and chunk-cursor tests require CI verification; no hosted
cleanup or private retention claim.

Dec 27: [Verify 52111944007](https://github.com/Qasim00760/tasdeeq/actions/runs/52111944007)
on c271344 passed migration 005, all seven demo tests (including cleanup
partial-failure, retry isolation, and chunk progress), 133 Python, 15 frontend
and eight browser tests (156 functional checks), both Windows jobs, recovery,
cached evaluation, local OCR reports, secret scan and container. Only the Pillow
audit remains failed. The source viewer now has independent preview loading/error
and same-page retry state; a fresh signed ticket is used without resetting the
invoice record, decision comment, selected field, zoom or rotation. New 375 px
browser fault/recovery test awaits CI. No new approval or file access bypass.

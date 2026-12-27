# Production-readiness review (2026-12-26)

## What was verified

The deployed public sample workspace opens as clerk. In the sample INV-204, the printed subtotal is SAR 2,400; the recorded extraction reported SAR 2,430. The three checks correctly identified the source, subtotal and total discrepancies. Correcting the subtotal against the PDF and saving cleared the checks and moved the invoice to **Ready for approval**, not Approved. This is a recorded-provider demo, not a new live Gemini extraction. The private production provider was not tested with customer invoices.

The existing held-out evaluation uses 72 of 288 synthetic documents across unseen layouts. Overall ten-field accuracy is 95.6% (674/705) versus the narrow text-layer baseline at 26.4% (186/705). English: 100%; Arabic: 87.2%; bilingual: 99.6%; degraded: 89.1%. Arabic invoice number (56.5%), tax number (66.7%), IBAN (62.5%) and line F1 (53.1%) are the weakest results. The original wrong-reaching-ready metric was 35.6% (21/59); that includes warnings and does not mean these invoices were approved or paid. No customer-data accuracy claim is supported.

## Changes in this review

- A duplicate supplier/invoice-number pair now blocks even if its amount or currency changes. A changed invoice may be legitimate, but must be reviewed, not treated as a new payable automatically.
- A normalized literal source that disagrees with the model value no longer qualifies as verified. Material unverified financial fields require manual confirmation. Persisted evidence is rechecked at approval, including evidence from earlier reads.
- Incorrect line arithmetic is now a block rather than a warning. A human correction or a documented authorized exception is necessary before readiness.
- Quality presents key metrics and reports how many exact issue-free cases reach readiness, alongside wrong cases reaching readiness. This explicitly measures the additional manual-review workload instead of making safety improvements look like better OCR.
- The model, prompts, held-out data and cached responses are unchanged; see [the regenerated evaluation](evaluation.md) for the controlled comparison. The new rules improve routing, not the measured extraction accuracy.

## Remaining work, in priority order

| Priority | Gap | Acceptance check / implementation direction |
| --- | --- | --- |
| P0 | Arabic and low-quality images | Add an independent document-text/OCR path (including Arabic-Indic digits), page/field evidence, and safe conflict handling. For Saudi structured invoices, ingest UBL XML or PDF/A-3 embedded XML before vision; validate schema and business rules. Never silently guess identifiers. Evaluate a separate legally obtained, anonymized set of real layouts; report Arabic and scanned critical-field exact match and line recall individually. |
| P0 | Remaining wrong cases reach ready | Inspect error taxonomy and warning policies using development data, then freeze rules and test on a fresh holdout. Require deliberate, recorded review of bank changes, vendor identity, suspicious duplicates, taxes and credit/debit notes; no uncontrolled auto-payment. Aim for zero high-risk seeded bad cases reaching ready and publish clean-case hold rate alongside it. |
| P0 | Supplier identity and receipts | Replace name-only matches with stable supplier identifiers and verified bank-change workflow. Expand invoice/PO-only checks to configurable three-way matching against actual goods received or services certified, including partial deliveries, multiple POs, returns and mixed units. Include approval/rejection tests and concurrent quantity-allocation tests. |
| P0 | Sensitive data handling | Before a real customer pilot, confirm organization isolation and least privilege; segregated storage, malware scanning, document-renderer resource limits, retention/deletion, encrypted backups, restore drill, provider processing agreement and regional requirements. Existing checks do not establish regulatory certification. |
| P1 | Production reliability | Separate API/worker when traffic warrants; monitor queue age, errors, p95 duration, provider usage, maximum daily spend and job retry failures. Test crashes, duplicated deliveries, concurrency, large documents and degraded upstreams against synthetic traffic. Document on-call and recovery steps. |
| P1 | Finance workflow completeness | Add payment-independent account/ledger exports, configurable GST/VAT treatments, vendor master approval, role provisioning and ERP integrations. Preserve immutable correction history; validate export idempotency and reconciliation totals. |
| P1 | User experience | Add Arabic RTL interface, explicit demo/private mode, upload-progress status, clear version conflicts, keyboard-centered review, accessible/mobile pages, and quality trends. Measure review time and percentage requiring corrections in a pilot. |

## Reference material

- [Oracle Payables: duplicate invoices](https://docs.oracle.com/cd/A60725_05/html/comnls/us/ap/duplinv.htm) and [matching invoice lines](https://docs.oracle.com/en/cloud/saas/financials/fappp/matching-invoice-lines.html) — supplier/invoice identity and purchase/receipt matching patterns.
- [ZATCA e-invoice specifications](https://zatca.gov.sa/en/e-invoicing/systemsdevelopers/pages/e-invoice-specifications.aspx) and [implementation resolution](https://zatca.gov.sa/en/E-Invoicing/Introduction/LawsAndRegulations/Documents/E-Invoicing%20Implementation%20Resolution_EN.pdf) — Saudi structured invoice data, XML and PDF/A-3. Tasdeeq is an accounts-payable reviewer, not an invoice-issuance or clearance system; regulatory obligations depend on the use case.
- [OWASP File Upload Cheat Sheet](https://cheatsheetseries.owasp.org/cheatsheets/File_Upload_Cheat_Sheet.html) — defense in depth for untrusted uploads.
- [NIST AI RMF](https://www.nist.gov/itl/ai-risk-management-framework) — risk evaluation, human oversight and monitoring.

Release gate: run the full CI workflow, then test the deployed sample and private test workspace with authorized dummy files only. Do not describe the app as enterprise-ready until the P0 items and actual-user evaluation are addressed.

## Controlled private financial pilot (implementation, not certification)

This phase makes real-document processing fail closed and introduces a narrowly scoped, human-reviewed accounts-payable pilot.

- Set PRIVATE_PROVIDER=local on a private deployment to extract provisional English and Arabic labelled values using its own PDF text and Tesseract OCR. It does not send invoice images or text to Google or another AI vendor. Missing/ambiguous values and line items must be completed by the clerk against the original. OCR errors are possible; the financial gate requires an explicit full-document review every save.
- The public and private recorded modes accept only bundled fictional documents. Private Gemini without PRIVATE_EXTERNAL_DOCUMENTS_APPROVED=true also accepts only bundled fictional documents, including previously queued jobs. The external flag is not evidence that a provider has appropriate data terms; the deployment operator must first arrange and verify them. Free Gemini is not appropriate for confidential invoices under [Google's terms](https://aistudio.google.com/docs/terms). Unapproved fallback processing is disabled for financial-mode documents.
- The pilot accepts positive, tax-exclusive or exempt standard invoices in SAR, AED or PKR with an existing verified supplier and unique tax ID, exact PO SKU, PO and independently recorded receipts, positive quantities, reconciled prices, net amounts, tax and total. It holds unusual adjustments and credit/debit notes rather than guessing. Subtotal and tax must be explicitly recorded, even if zero. No automatic payment, and no financial-mode override of an active hold.
- An authorized administrator imports receipts with receipts.csv. The reference, PO, SKU, date and quantity must come from independently verified goods/service acceptance records; duplicate references, future dates, unknown PO/SKU and quantities beyond what was ordered are rejected. The workspace lock protects receipt imports and approval allocation. This is a basic three-way model; partial receipts are supported, but returns and receipt reversal workflows, unit conversions, mixed tax modes and legitimate non-PO expenses require additional design and tests.
- Older approvals made without the new financial review cannot be newly exported in financial mode. Bank details printed on documents must match a valid recorded vendor IBAN. Bank changes remain on hold until independently verified and the trusted master is updated externally; this app does not initiate payments.

Before handling customer data, run a fresh private synthetic test, representative anonymized and permissioned invoice evaluation, malware isolation/resource and retention checks, backup/restore exercise, data-processing review and user acceptance with the finance team. The public demo and synthetic benchmark alone are not these checks. For Saudi structured document validation, use the [ZATCA XML standard](https://zatca.gov.sa/en/e-invoicing/systemsdevelopers/pages/e-invoice-specifications.aspx); no ZATCA clearance or legal compliance certification is claimed.

### Structured source and bank change controls

The local reader also accepts PDF documents with exactly one bounded UBL invoice XML attachment for review. The structured financial lane is deliberately narrower: one explicit Saudi standard tax invoice type code 388, subtype 0100000 without special transaction flags, profile reporting:1.0, seller country SA and a matching verified SA supplier master. This classification follows [ZATCA XML standard v1.2, sections 11.2.1 and 13.3.4](https://www.zatca.gov.sa/ar/E-Invoicing/SystemsDevelopers/Documents/20230519_ZATCA_Electronic_Invoice_XML_Implementation_Standard_%20vF.pdf#page=31), not the PDF title, common UBL root or currency. Missing/repeated type, credit (381), debit (383), prepayment (386), simplified, flagged, unrecognized profiles, country mismatches and prepayment adjustments remain held even if a reviewer relabels the document as an invoice. Other jurisdictions’ structured profiles are not yet validated; ordinary digital/manual review remains available for the supported UAE/Pakistan workflow. Previously processed XML missing explicit classification evidence cannot be newly approved/exported. This is classification, not full schema, legal, signature or clearance validation. The parser rejects external entities, DTDs, unsupported attachments and oversized or malformed XML. It proposes a constrained set of header/line values; the review UI shows the XML candidate. The financial gate stops discrepancies between the extracted/reviewed values and XML, including conflicts between clearly labelled visible PDF values and the XML. It does not certify signatures, clearance, all XSD elements or country business rules. Unsupported charges, allowances and price base units are held. Standalone XML and debit/credit notes are not supported by the pilot.

Private financial-mode supplier bank changes require an administrator request with an internal evidence reference and an independent approver decision after out-of-band verification using established contact details. The requestor cannot approve even if their role changes. A pending change holds related invoices and exports; an approved change updates the supplier master with immutable audit events. Export rechecks current supplier tax/IBAN and pending bank requests. Financial-mode external webhooks are disabled; reviewed XLSX/CSV/JSON downloads remain available. No direct payment actions are included.

The first public code release must pass full database integration and browser tests, dependency and secret scans, reproducible existing evaluation, and the combined API/worker container check. A subsequent private pilot requires validated supplier/receipt records, isolated sample accounts, access controls, backup/restore, actual permissioned representative documents, a confidentiality review and independent finance acceptance. Free-provider terms prohibit uploading confidential customer data without appropriate arrangements. Neither the local OCR nor the prior synthetic Gemini evaluation is a promise of exact financial data.

### Local reader performance and demo recovery

The local-labels-ocr-v4 implementation uses positioned PDF glyphs to corroborate OCR-labelled rows, explicit TSV confidence, conservative conflicting-ID handling and raster preprocessing. Uncertain values are left missing. It never makes a financial approval decision. Distinct invoice IDs in one document trigger a multiple-invoice hold.

Exploratory synthetic rerun (72 fixed documents, Tesseract 5.5.0, English + Arabic language data; this set has already informed engineering decisions, so this is **not a fresh independent accuracy claim**):

| Group | Exact / scored | Missing | Wrong nonempty |
|---|---:|---:|---:|
| All | 554 / 705 (78.6%) | 143 | 8 |
| English | 199 / 235 | 35 | 1 |
| Arabic | 151 / 235 | 81 | 3 |
| Bilingual | 204 / 235 | 27 | 4 |
| Clean | 511 / 558 | 47 | 0 |
| Degraded | 43 / 147 | 96 | 8 |

This is a separate measurement from the previously cached Gemini benchmark (95.6%); it measures only the same ten key headers, not line extraction. Degraded scan quality is especially poor: the local reader is a reviewer aid, not an autonomous invoice extractor. CI now records a separate local-reader report with field-level exact/missing/wrong counts; independent anonymized real invoices and new unseen layouts are still needed. A fictional Arabic raster E2E test exercises manual entry, receipt shortage, independent approval and exported amount reconciliation.

The private pilot now holds unresolved material warnings (dates, tax rates and formats, similar invoices, invalid QR) rather than permitting a warning-only approval. Tax-exclusive pilot lines require a positive rate; explicitly exempt records require zero. Legitimate zero-rated, mixed tax, or duplicate-similarity exceptions need separately designed evidence and authorization. A public demo with an expired workspace key now receives a newly generated isolated key on entry instead of a first-click error; an active key still switches roles in the same workspace.

### Matched format diagnostic (separate six-header experiment)

The original 72-document local-reader comparison's "clean" group comprises native digital PDFs, whereas its "degraded" group comprises transformed JPEGs of **different** cases. It does not establish accuracy on clear images or isolate the effect of degradation.

Run `python -m scripts.evaluate_matched --output /tmp/matched-format.json` to score nine new fictional six-header fixtures (three English, three Arabic, three bilingual) in four matched formats. Each pair retains the same printed values; the image-only PDF is built from the identical PNG pixels and checked for absence of selectable text. The degraded JPEG uses resize, blur, rotation and compression. The fixtures are deliberately marked not payable and contain a fake IBAN. This diagnostic is separate from the 72-case report; it does not score line items or approval decisions.

Local exploratory run with `local-labels-ocr-v4` and Tesseract 5.5.0:

| Matched format | Exact / 54 | Missing | Wrong nonempty |
| --- | ---: | ---: | ---: |
| Native-text digital PDF | 39 | 15 | 0 |
| Clear raster PNG (1395 × 1800) | 14 | 40 | 0 |
| Image-only PDF wrapping the same PNG | 14 | 39 | 1 |
| Degraded JPEG | 2 | 52 | 0 |

Arabic native PDF: 9/18 exact; Arabic image-only PDF: 2/18 exact, 15 missing, one wrong nonempty (fictional total 1979.61 read as 1). No raster IBAN was read correctly. The reader's PDF rendering and image preprocessing differ, so the same-pixels pair compares the full input-format pipeline, not just the OCR engine. A zero wrong count with almost all fields missing is **not** high accuracy. CI records a separate matched-format artifact with per-field and per-language exact/missing/wrong counts.

First authorized private shadow pilot: restrict OCR-assisted review to supported PO-backed digital PDFs with usable native text, or separately validated structured XML. Image-only inputs (including raster-only PDFs and otherwise clear photos) require manual entry/rescan, and every field and line still needs human comparison with the source. The diagnostic is small, generated and not representative of real vendor documents; test a new permissioned anonymized batch and compare review effort and reconciled outcomes before widening the lane. No automatic accounting posting or payment.


### Backup, source integrity and hosting costs

A PostgreSQL backup alone does not recover Storage objects:
[Supabase database backups](https://supabase.com/docs/guides/platform/backups)
exclude object bytes. Financial-mode approval and export now check the original
file against its upload SHA-256; a missing or changed source blocks the
operation (including re-downloading an earlier export). All previews and
worker reads verify the stored hash before rendering or extraction.

The CI recovery drill uses two disposable local PostgreSQL databases, one
fictional recorded invoice, independently backed-up original bytes and a
separate restore directory. The database-only restore must deny source access
and export; after copying the independent object backup, it reconciles
original hash, authenticated preview, tenant denial, approval/audit history,
PO allocation and the exact cached XLSX. The runtime is logged; it is not a
hosted recovery-time estimate. Prior to using actual customer data, require a
consistent maintenance-window backup of database plus private Storage objects,
with encrypted independently retained backups, a manifest of organization and
object identifiers and hashes, and a separate authorized test restore of both
parts. Verify zero missing/mismatched originals before enabling approvals,
a new signing key and revoked restored sessions, correct private bucket
configuration and two-account isolation. The local drill is not evidence of
recoverability of Supabase Auth or its hosted Storage service. [CI verification on 5c76350](https://github.com/Qasim00760/tasdeeq/actions/runs/52053505040/job/160949830089) completed this single-fictional-invoice exercise in six seconds with zero missing or mismatched originals. That measured elapsed time is not a production recovery objective.

Keep the personal portfolio demo separate from a commercial or operational
financial pilot. [Vercel Hobby](https://vercel.com/docs/plans/hobby) is intended
for personal non-commercial use. On [Railway Free](https://docs.railway.com/pricing/free-plan),
the included usage allowance is limited; usage beyond credits can stop the
service. The worker's outbound one-second database poll can interfere with
[Railway serverless sleeping](https://docs.railway.com/deployments/serverless).
The 512 MB container-start check is not a cost estimate or load test.
Before relying on continuous availability, review the actual workspace
plan, credit/reset date, no-traffic CPU/RAM and network usage, then measure
spend and recovery under expected traffic. Do not assume a no-card demo is
a reliable or permitted no-cost customer service. Do not buy a plan without
the owner's decision.


### Private finance workbook handoff

New financial-mode XLSX snapshots include a first-sheet Batch summary with a
stable organization-scoped reference derived from the existing exact-selection
export key, invoice and line counts, and actual subtotal, tax, total and amount
due grouped by currency. Amounts are summed in Decimal from the same snapshot
and written as exact text; missing values or unknown currency are marked
incomplete. The XLSX filename carries the reference and the audit event for new
batches records it. Repeat and reordered selections keep the same cached bytes;
different selections have different references and may overlap. Pre-existing
cached XLSX files retain their original bytes and may lack a Batch summary.
These are reviewed data downloads, not accounting postings or payment
instructions. Reconcile against an independently known selection/import report;
there is no cross-currency conversion or downstream posting deduplication.

XLSX preserves leading-zero identifiers as text. For CSV imports, explicitly
set invoice, tax, bank and reference columns to Text in your spreadsheet;
opening CSV directly may coerce identifiers. See [Microsoft's import guidance](https://support.microsoft.com/en-us/excel/keeping-leading-zeros-and-large-numbers).
CSV/JSON schemas remain unchanged.

### Perspective correction diagnostic (not integrated)

One offline comparison against Qasim's public Document Scanner corner/warp
pipeline used 24 fictional camera-simulated photos and six critical fields,
with Tesseract 5.5.0 and OpenCV 5.1.0 outside the application. The sets contained
oblique, flat, tightly cropped and low-contrast blurred examples, including
marginal invoice IDs and Arabic-Indic zeros. Current versus warp-only
(exact / missing / wrong nonempty): oblique 5 / 65 / 2 vs 16 / 52 / 4;
flat 7 / 10 / 1 vs 7 / 11 / 0; cropped 0 / 36 / 0 in both; low contrast
1 / 17 / 0 vs 5 / 12 / 1. The crop guard rejected six false quadrilaterals;
oblique p95 runtime 1.14 vs 1.21 seconds. New false Arabic IDs and totals
and one truncated English tax ID disqualify integration despite some English
gains. The existing reader, original source and all manual-review requirements
remain unchanged. These are simulated photos, not physical phone captures or
representative customer invoice validation.


### Bounded public demo housekeeping

The shared worker gives the invoice queue a claim before each bounded demo
cleanup batch. Migration 005 records a durable cleanup lease, retry time,
attempt count and cursor on the already RLS-protected organizations table.
Expired workspaces remain inaccessible and expired/deleting organizations
cannot claim queued invoice jobs. One cleanup step deletes at most 1,000 exact
UUID-based object keys through the supported Storage API (not object metadata
SQL), with no database transaction held during network I/O. Only a successful
removal advances the cursor or deletes the organization's application rows.
A partial failure leaves the rows and cursor intact; backoff allows the next
healthy expired workspace to progress and retry safely after earlier keys are
already absent. Active or non-expiring workspaces are not selected. The
single worker may still wait for one request, spare-workspace preparation or
a long invoice parse; measure live queue age and isolation under load before
a customer pilot. Storage version retention is a separate hosted setting.
See [Supabase delete objects](https://supabase.com/docs/guides/storage/management/delete-objects).
No hosted deletion or traffic test is implied by these disposable fixtures.

Monitor aggregate queue age and backlog separately from expired demo count,
oldest eligible expiry and cleanup_attempts. Alert on age/backlog growth or
repeated cleanup errors; use only aggregate operational counts, not invoices
or file keys. Hosted versioning, private retention and disaster recovery
remain separate verification tasks.

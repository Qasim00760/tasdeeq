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

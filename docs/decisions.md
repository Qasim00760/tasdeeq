# Decisions and reference material

Checked 21 December 2026. These are editable screening rules. Confirm the supplier jurisdiction, invoice date, transaction type and exceptions with the finance team before relying on them.

## Country defaults

| Country | Starting default | Number screening | Source |
|---|---|---|---|
| Saudi Arabia | 5% on 2018-01-01, 15% from 2020-07-01 | 15 digits, first and last 3 | [ZATCA VAT history](https://zatca.gov.sa/en/RulesRegulations/VAT/Pages/About-VAT.aspx) and [developer manual](https://zatca.gov.sa/en/E-Invoicing/Introduction/Guidelines/Documents/DEVELOPER-PORTAL-MANUAL.pdf#page=90) |
| UAE | 5% from 2018-01-01 | 15-digit TRN | [FTA VAT guide](https://tax.gov.ae/DataFolder/Files/Pdf/fta-importers%20new%20ENG.pdf#page=1) and [FTA e-invoicing](https://www.tax.gov.ae/en/taxes/Vat/uae.einvoicing.aspx) |
| Pakistan | 18% federal standard goods rate from the 2023-02-14 notification | 13-digit STRN template inferred from FBR records | [FBR SRO 179](https://download1.fbr.gov.pk/SROs/20232151124337684SRO179-2023.pdf#page=1), [circular](https://download1.fbr.gov.pk/Docs/20232281524459451Circular01-2023SalesTaxFederalExcise.pdf#page=1) and [published STRN examples](https://download1.fbr.gov.pk/Docs/2021981293021934STOG2of2022-Tier-1RetailersIntegrationPOS.pdf#page=2) |

The Pakistan format is a heuristic for sales tax registrations. The sources do not establish a universal length requirement for all taxpayer IDs. NTN, CNIC, provincial services and sector-specific rates need separate policy. The system warns on unexpected rates or formats. It permits zero and exempt cases. If the supplier is unknown the currency can suggest the rule family for warnings. No check is made against a tax authority. Rounding tolerance of 0.02 in invoice currency, price tolerance 0.01 and approval limit 10,000 are application defaults chosen for demonstration. They are not statutory values.

Saudi QR logic compares the first five Base64 TLV tags. It uses the date if no time was printed. Review the [ZATCA technical guideline](https://www.zatca.gov.sa/en/E-Invoicing/Introduction/Guidelines/Documents/E-invoicing-Detailed-Technical-Guideline.pdf). Matching data cannot establish authenticity. Unreadable or unsupported QR content may require manual review.

## Provider and verification

The default model identifier, inline PDF handling and structured responses were checked against Google's [model list](https://ai.google.dev/gemini-api/docs/models), [document guide](https://ai.google.dev/gemini-api/docs/document-processing), [structured output guide](https://ai.google.dev/gemini-api/docs/structured-output) and [generateContent API](https://ai.google.dev/api/generate-content). No sampling knobs are sent. Live calls require separate verification. The strict schema deliberately has no approval, export or status fields. The optional fallback accepts rendered page images and the same response contract. It is activated only when deliberately configured and the initial provider reaches its last attempt.

The [published standard pricing](https://aistudio.google.com/docs/pricing#gemini-3.8-flash) is used for Gemini 3.8 Flash list-price estimates where token counts exist. Input/output USD per million are 0.75/3.75 through December 2026 and 1.50/7.50 from January 2027 per the published schedule. Check the schedule again before relying on this estimate. Unpriced models, including the default `gemini-3.5-flash-lite`, show unavailable. Recorded fixtures incur no provider call.

## Workflow and tooling

[BILL's approver reference](https://www.bill.com/accountant-resource-center/articles/ap-setup-reference-guide-the-approver-role) and [Ramp's processing overview](https://ramp.com/blog/accounts-payable/invoice-processing-explained) informed the separation between review, approval and exception handling. The split review layout, keyboard navigation and visual design are original.

The implementation uses the requested stack. SQLAlchemy Core owns transactions. Postgres owns jobs and row locks. React and TypeScript use Vite with Tailwind and custom CSS. Private local file storage supports isolated tests. Cloud storage remains the default. We used a temporary PostgreSQL 19 installation here because the host had no database server. CI uses PostgreSQL 17. Chromium 158 from a temporary npm package was used for Playwright because the browser CDN download failed. No bundled browser or local model belongs to the project.

The supplied file arrived as Pasted text.txt. Its bytes were copied unchanged to PROJECT_SPEC.md. No hosted project, account or paid resource was created.

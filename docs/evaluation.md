# Extraction evaluation

288 synthetic invoices across 12 layouts. Development uses layouts 00–08. Test uses 09–11 (72 files). English, Arabic and bilingual samples cover Saudi Arabia, the UAE and Pakistan. Files include multi-page PDFs, simulated camera degradation and credit notes.

Gemini (gemini-3.5-flash-lite) is not yet run. 0 of 72 test responses are cached. The baseline reads English labels followed by a newline in the PDF text layer. It has no OCR or line parser. Results on synthetic documents may not generalize to real invoices.

The ten key fields are invoice number, issue and due dates, supplier, tax number, IBAN, currency, subtotal, tax amount and total. They were chosen before any Gemini result was seen. Field scores exclude pairs where both values are absent. Lines require an exact normalized row match. Wrong means a transcription error or a planted issue, including warnings. Wrong reaching ready uses all wrong cases as denominator. Detection and false alarm rates use positive and negative cases separately. Latency measures successful provider calls. Estimated cost uses published token prices, not a bill. Partial runs exclude missing responses. An unusable answer after four attempts counts as wrong on every field.

## Text-layer baseline

| Metric | All | en | ar | bilingual | clean | degraded |
|---|---|---|---|---|---|---|
| Ten key fields combined | 26.4% (186/705) | 79.1% (186/235) | 0.0% (0/235) | 0.0% (0/235) | 33.3% (186/558) | 0.0% (0/147) |
| Field · type | 52.8% (38/72) | 79.2% (19/24) | 0.0% (0/24) | 79.2% (19/24) | 66.7% (38/57) | 0.0% (0/15) |
| Field · invoice_number | 27.5% (19/69) | 82.6% (19/23) | 0.0% (0/23) | 0.0% (0/23) | 33.3% (19/57) | 0.0% (0/12) |
| Field · issue_date | 26.1% (18/69) | 78.3% (18/23) | 0.0% (0/23) | 0.0% (0/23) | 33.3% (18/54) | 0.0% (0/15) |
| Field · issue_time | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · due_date | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · po_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · currency | 26.1% (18/69) | 78.3% (18/23) | 0.0% (0/23) | 0.0% (0/23) | 33.3% (18/54) | 0.0% (0/15) |
| Field · language | 0.0% (0/72) | 0.0% (0/24) | 0.0% (0/24) | 0.0% (0/24) | 0.0% (0/57) | 0.0% (0/15) |
| Field · supplier | 26.1% (18/69) | 78.3% (18/23) | 0.0% (0/23) | 0.0% (0/23) | 33.3% (18/54) | 0.0% (0/15) |
| Field · supplier_ar | 0.0% (0/46) | N/A (0) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/36) | 0.0% (0/10) |
| Field · tax_number | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · address | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · iban | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · buyer | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · buyer_tax_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · subtotal | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · discount | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · tax_rate | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · tax_amount | 26.4% (19/72) | 79.2% (19/24) | 0.0% (0/24) | 0.0% (0/24) | 33.3% (19/57) | 0.0% (0/15) |
| Field · shipping | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · total | 26.1% (18/69) | 78.3% (18/23) | 0.0% (0/23) | 0.0% (0/23) | 33.3% (18/54) | 0.0% (0/15) |
| Field · amount_due | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · original_invoice | 33.3% (1/3) | 100.0% (1/1) | 0.0% (0/1) | 0.0% (0/1) | 33.3% (1/3) | N/A (0) |
| Field · tax_mode | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |

## Gemini

Not yet run.

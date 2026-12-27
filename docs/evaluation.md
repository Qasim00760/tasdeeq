# Extraction evaluation

288 synthetic invoices across 12 layouts. Development uses layouts 00–08. Test uses 09–11 (72 files). English, Arabic and bilingual samples cover Saudi Arabia, the UAE and Pakistan. Files include multi-page PDFs, simulated camera degradation and credit notes.

Gemini (gemini-3.5-flash-lite) is complete. 72 of 72 test responses are cached. The baseline reads English labels followed by a newline in the PDF text layer. It has no OCR or line parser. Results on synthetic documents may not generalize to real invoices.

The ten key fields are invoice number, issue and due dates, supplier, tax number, IBAN, currency, subtotal, tax amount and total. They were chosen before any Gemini result was seen. Field scores exclude pairs where both values are absent. Lines require an exact normalized row match. Wrong means a transcription error or a planted issue, including warnings. Wrong reaching ready uses all wrong cases as denominator; clean reaching ready uses exact cases with no planted issues, to reveal the manual-review tradeoff. Detection and false alarm rates use positive and negative cases separately. Latency measures successful provider calls. Estimated cost uses published token prices, not a bill. Partial runs exclude missing responses. An unusable answer after four attempts counts as wrong on every field.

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

| Metric | All | en | ar | bilingual | clean | degraded |
|---|---|---|---|---|---|---|
| Ten key fields combined | 95.6% (674/705) | 100.0% (235/235) | 87.2% (205/235) | 99.6% (234/235) | 97.3% (543/558) | 89.1% (131/147) |
| Field · type | 100.0% (72/72) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (57/57) | 100.0% (15/15) |
| Field · invoice_number | 85.5% (59/69) | 100.0% (23/23) | 56.5% (13/23) | 100.0% (23/23) | 89.5% (51/57) | 66.7% (8/12) |
| Field · issue_date | 100.0% (69/69) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (54/54) | 100.0% (15/15) |
| Field · issue_time | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · due_date | 98.6% (71/72) | 100.0% (24/24) | 95.8% (23/24) | 100.0% (24/24) | 100.0% (57/57) | 93.3% (14/15) |
| Field · po_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · currency | 100.0% (69/69) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (54/54) | 100.0% (15/15) |
| Field · language | 100.0% (72/72) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (57/57) | 100.0% (15/15) |
| Field · supplier | 98.6% (68/69) | 100.0% (23/23) | 95.7% (22/23) | 100.0% (23/23) | 100.0% (54/54) | 93.3% (14/15) |
| Field · supplier_ar | 97.8% (45/46) | N/A (0) | 95.7% (22/23) | 100.0% (23/23) | 100.0% (36/36) | 90.0% (9/10) |
| Field · tax_number | 87.5% (63/72) | 100.0% (24/24) | 66.7% (16/24) | 95.8% (23/24) | 93.0% (53/57) | 66.7% (10/15) |
| Field · address | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · iban | 87.5% (63/72) | 100.0% (24/24) | 62.5% (15/24) | 100.0% (24/24) | 91.2% (52/57) | 73.3% (11/15) |
| Field · buyer | 100.0% (72/72) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (57/57) | 100.0% (15/15) |
| Field · buyer_tax_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · subtotal | 98.6% (71/72) | 100.0% (24/24) | 95.8% (23/24) | 100.0% (24/24) | 100.0% (57/57) | 93.3% (14/15) |
| Field · discount | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · tax_rate | 98.6% (71/72) | 100.0% (24/24) | 95.8% (23/24) | 100.0% (24/24) | 100.0% (57/57) | 93.3% (14/15) |
| Field · tax_amount | 100.0% (72/72) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (24/24) | 100.0% (57/57) | 100.0% (15/15) |
| Field · shipping | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · total | 100.0% (69/69) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (23/23) | 100.0% (54/54) | 100.0% (15/15) |
| Field · amount_due | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · original_invoice | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| Field · tax_mode | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Unusable answers | 0.0% (0/72) | 0.0% (0/24) | 0.0% (0/24) | 0.0% (0/24) | 0.0% (0/57) | 0.0% (0/15) |
| Line precision | 83.6% (61/73) | 100.0% (24/24) | 52.0% (13/25) | 100.0% (24/24) | 87.7% (50/57) | 68.8% (11/16) |
| Line recall | 84.7% (61/72) | 100.0% (24/24) | 54.2% (13/24) | 100.0% (24/24) | 87.7% (50/57) | 73.3% (11/15) |
| Line F1 | 84.1% (122/145) | 100.0% (48/48) | 53.1% (26/49) | 100.0% (48/48) | 87.7% (100/114) | 71.0% (22/31) |
| No extraction correction | 75.0% (54/72) | 100.0% (24/24) | 29.2% (7/24) | 95.8% (23/24) | 78.9% (45/57) | 60.0% (9/15) |
| Wrong reaching ready | 16.9% (10/59) | 27.8% (5/18) | 0.0% (0/23) | 27.8% (5/18) | 21.7% (10/46) | 0.0% (0/13) |
| Clean reaching ready | 61.5% (8/13) | 83.3% (5/6) | 0.0% (0/1) | 50.0% (3/6) | 72.7% (8/11) | 0.0% (0/2) |
| Detected · due | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · due | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · duplicate | 83.3% (5/6) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) | 100.0% (3/3) | 66.7% (2/3) |
| False alarms · duplicate | 0.0% (0/66) | 0.0% (0/22) | 0.0% (0/22) | 0.0% (0/22) | 0.0% (0/54) | 0.0% (0/12) |
| Detected · file | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · file | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · future | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · future | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · iban | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · iban | 4.3% (3/69) | 0.0% (0/23) | 13.0% (3/23) | 0.0% (0/23) | 5.6% (3/54) | 0.0% (0/15) |
| Detected · line | 66.7% (2/3) | 100.0% (1/1) | 0.0% (0/1) | 100.0% (1/1) | N/A (0) | 66.7% (2/3) |
| False alarms · line | 4.3% (3/69) | 0.0% (0/23) | 13.0% (3/23) | 0.0% (0/23) | 5.3% (3/57) | 0.0% (0/12) |
| Detected · missing_currency | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_currency | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · missing_invoice_number | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | N/A (0) | 100.0% (3/3) |
| False alarms · missing_invoice_number | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/57) | 0.0% (0/12) |
| Detected · missing_issue_date | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_issue_date | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · missing_supplier | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_supplier | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · missing_total | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_total | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · qr | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · qr | 0.0% (0/69) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/23) | 0.0% (0/54) | 0.0% (0/15) |
| Detected · rate | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · rate | 1.4% (1/69) | 0.0% (0/23) | 4.3% (1/23) | 0.0% (0/23) | 0.0% (0/54) | 6.7% (1/15) |
| Detected · similar | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · similar | 1.4% (1/69) | 0.0% (0/23) | 4.3% (1/23) | 0.0% (0/23) | 0.0% (0/54) | 6.7% (1/15) |
| Detected · subtotal | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · subtotal | 1.4% (1/69) | 0.0% (0/23) | 4.3% (1/23) | 0.0% (0/23) | 1.9% (1/54) | 0.0% (0/15) |
| Detected · tax_number | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | N/A (0) | 100.0% (3/3) |
| False alarms · tax_number | 11.6% (8/69) | 0.0% (0/23) | 30.4% (7/23) | 4.3% (1/23) | 7.0% (4/57) | 33.3% (4/12) |
| Detected · total | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · total | 1.4% (1/69) | 0.0% (0/23) | 4.3% (1/23) | 0.0% (0/23) | 0.0% (0/54) | 6.7% (1/15) |
| Detected · unknown | 100.0% (6/6) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (6/6) | N/A (0) |
| False alarms · unknown | 1.5% (1/66) | 0.0% (0/22) | 4.5% (1/22) | 0.0% (0/22) | 0.0% (0/51) | 6.7% (1/15) |
| Median ms | 3016.0 | 3338.5 | 2931.5 | 3000.0 | 3012 | 3270 |
| p95 ms | 9334 | 10481 | 5346 | 7684 | 9334 | 31868 |
| List price USD / invoice | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable |

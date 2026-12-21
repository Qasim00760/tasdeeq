# Extraction evaluation

288 synthetic invoices across 12 layouts. Development uses layouts 00–08. Test uses 09–11 (72 files). English, Arabic and bilingual samples cover Saudi Arabia, the UAE and Pakistan. Files include multi-page PDFs, simulated camera degradation and credit notes.

Gemini (gemini-3.5-flash-lite) is partial. 65 of 72 test responses are cached. The baseline reads English labels followed by a newline in the PDF text layer. It has no OCR or line parser. Results on synthetic documents may not generalize to real invoices.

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

| Metric | All | en | ar | bilingual | clean | degraded |
|---|---|---|---|---|---|---|
| Ten key fields combined | 95.3% (605/635) | 100.0% (215/215) | 85.9% (176/205) | 99.5% (214/215) | 97.2% (484/498) | 88.3% (121/137) |
| Field · type | 100.0% (65/65) | 100.0% (22/22) | 100.0% (21/21) | 100.0% (22/22) | 100.0% (51/51) | 100.0% (14/14) |
| Field · invoice_number | 83.9% (52/62) | 100.0% (21/21) | 50.0% (10/20) | 100.0% (21/21) | 88.2% (45/51) | 63.6% (7/11) |
| Field · issue_date | 100.0% (62/62) | 100.0% (21/21) | 100.0% (20/20) | 100.0% (21/21) | 100.0% (48/48) | 100.0% (14/14) |
| Field · issue_time | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · due_date | 98.5% (64/65) | 100.0% (22/22) | 95.2% (20/21) | 100.0% (22/22) | 100.0% (51/51) | 92.9% (13/14) |
| Field · po_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · currency | 100.0% (62/62) | 100.0% (21/21) | 100.0% (20/20) | 100.0% (21/21) | 100.0% (48/48) | 100.0% (14/14) |
| Field · language | 100.0% (65/65) | 100.0% (22/22) | 100.0% (21/21) | 100.0% (22/22) | 100.0% (51/51) | 100.0% (14/14) |
| Field · supplier | 98.4% (61/62) | 100.0% (21/21) | 95.0% (19/20) | 100.0% (21/21) | 100.0% (48/48) | 92.9% (13/14) |
| Field · supplier_ar | 97.6% (40/41) | N/A (0) | 95.0% (19/20) | 100.0% (21/21) | 100.0% (31/31) | 90.0% (9/10) |
| Field · tax_number | 86.2% (56/65) | 100.0% (22/22) | 61.9% (13/21) | 95.5% (21/22) | 92.2% (47/51) | 64.3% (9/14) |
| Field · address | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · iban | 87.7% (57/65) | 100.0% (22/22) | 61.9% (13/21) | 100.0% (22/22) | 92.2% (47/51) | 71.4% (10/14) |
| Field · buyer | 100.0% (65/65) | 100.0% (22/22) | 100.0% (21/21) | 100.0% (22/22) | 100.0% (51/51) | 100.0% (14/14) |
| Field · buyer_tax_number | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · subtotal | 98.5% (64/65) | 100.0% (22/22) | 95.2% (20/21) | 100.0% (22/22) | 100.0% (51/51) | 92.9% (13/14) |
| Field · discount | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · tax_rate | 98.5% (64/65) | 100.0% (22/22) | 95.2% (20/21) | 100.0% (22/22) | 100.0% (51/51) | 92.9% (13/14) |
| Field · tax_amount | 100.0% (65/65) | 100.0% (22/22) | 100.0% (21/21) | 100.0% (22/22) | 100.0% (51/51) | 100.0% (14/14) |
| Field · shipping | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · total | 100.0% (62/62) | 100.0% (21/21) | 100.0% (20/20) | 100.0% (21/21) | 100.0% (48/48) | 100.0% (14/14) |
| Field · amount_due | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Field · original_invoice | 100.0% (2/2) | N/A (0) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (2/2) | N/A (0) |
| Field · tax_mode | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) | N/A (0) |
| Unusable answers | 0.0% (0/65) | 0.0% (0/22) | 0.0% (0/21) | 0.0% (0/22) | 0.0% (0/51) | 0.0% (0/14) |
| Line precision | 81.8% (54/66) | 100.0% (22/22) | 45.5% (10/22) | 100.0% (22/22) | 86.3% (44/51) | 66.7% (10/15) |
| Line recall | 83.1% (54/65) | 100.0% (22/22) | 47.6% (10/21) | 100.0% (22/22) | 86.3% (44/51) | 71.4% (10/14) |
| Line F1 | 82.4% (108/131) | 100.0% (44/44) | 46.5% (20/43) | 100.0% (44/44) | 86.3% (88/102) | 69.0% (20/29) |
| No extraction correction | 73.8% (48/65) | 100.0% (22/22) | 23.8% (5/21) | 95.5% (21/22) | 78.4% (40/51) | 57.1% (8/14) |
| Wrong reaching ready | 33.9% (19/56) | 38.9% (7/18) | 23.8% (5/21) | 41.2% (7/17) | 27.9% (12/43) | 53.8% (7/13) |
| Detected · due | 100.0% (2/2) | 100.0% (1/1) | N/A (0) | 100.0% (1/1) | 100.0% (2/2) | N/A (0) |
| False alarms · due | 0.0% (0/63) | 0.0% (0/21) | 0.0% (0/21) | 0.0% (0/21) | 0.0% (0/49) | 0.0% (0/14) |
| Detected · duplicate | 83.3% (5/6) | 100.0% (2/2) | 50.0% (1/2) | 100.0% (2/2) | 100.0% (3/3) | 66.7% (2/3) |
| False alarms · duplicate | 0.0% (0/59) | 0.0% (0/20) | 0.0% (0/19) | 0.0% (0/20) | 0.0% (0/48) | 0.0% (0/11) |
| Detected · file | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · file | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · future | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · future | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · iban | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · iban | 4.8% (3/62) | 0.0% (0/21) | 15.0% (3/20) | 0.0% (0/21) | 6.2% (3/48) | 0.0% (0/14) |
| Detected · line | 66.7% (2/3) | 100.0% (1/1) | 0.0% (0/1) | 100.0% (1/1) | N/A (0) | 66.7% (2/3) |
| False alarms · line | 4.8% (3/62) | 0.0% (0/21) | 15.0% (3/20) | 0.0% (0/21) | 5.9% (3/51) | 0.0% (0/11) |
| Detected · missing_currency | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_currency | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · missing_invoice_number | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | N/A (0) | 100.0% (3/3) |
| False alarms · missing_invoice_number | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/51) | 0.0% (0/11) |
| Detected · missing_issue_date | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_issue_date | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · missing_supplier | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_supplier | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · missing_total | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · missing_total | 0.0% (0/62) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/21) | 0.0% (0/48) | 0.0% (0/14) |
| Detected · qr | 100.0% (2/2) | 100.0% (1/1) | 100.0% (1/1) | N/A (0) | 100.0% (2/2) | N/A (0) |
| False alarms · qr | 0.0% (0/63) | 0.0% (0/21) | 0.0% (0/20) | 0.0% (0/22) | 0.0% (0/49) | 0.0% (0/14) |
| Detected · rate | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · rate | 1.6% (1/62) | 0.0% (0/21) | 5.0% (1/20) | 0.0% (0/21) | 0.0% (0/48) | 7.1% (1/14) |
| Detected · similar | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · similar | 1.6% (1/62) | 0.0% (0/21) | 5.0% (1/20) | 0.0% (0/21) | 0.0% (0/48) | 7.1% (1/14) |
| Detected · subtotal | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · subtotal | 1.6% (1/62) | 0.0% (0/21) | 5.0% (1/20) | 0.0% (0/21) | 2.1% (1/48) | 0.0% (0/14) |
| Detected · tax_number | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | N/A (0) | 100.0% (3/3) |
| False alarms · tax_number | 12.9% (8/62) | 0.0% (0/21) | 35.0% (7/20) | 4.8% (1/21) | 7.8% (4/51) | 36.4% (4/11) |
| Detected · total | 100.0% (3/3) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (1/1) | 100.0% (3/3) | N/A (0) |
| False alarms · total | 1.6% (1/62) | 0.0% (0/21) | 5.0% (1/20) | 0.0% (0/21) | 0.0% (0/48) | 7.1% (1/14) |
| Detected · unknown | 100.0% (6/6) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (2/2) | 100.0% (6/6) | N/A (0) |
| False alarms · unknown | 1.7% (1/59) | 0.0% (0/20) | 5.3% (1/19) | 0.0% (0/20) | 0.0% (0/45) | 7.1% (1/14) |
| Median ms | 3020 | 3338.5 | 2876 | 3028.5 | 3020 | 3128.5 |
| p95 ms | 9334 | 10481 | 5346 | 7684 | 9334 | 31868 |
| List price USD / invoice | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable | Unavailable |

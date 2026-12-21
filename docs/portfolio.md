# Project card

Tasdeeq is an English and Arabic invoice review application with deterministic checks, two-way purchase order matching and independent approval. Its local browser test processed three recorded sample PDFs in one batch, corrected a discrepancy by keyboard, approved the invoice under a different role and downloaded Excel.

## CV bullets

- Generated 288 synthetic documents in 12 layouts and held out 72 documents from three complete layouts for evaluation.
- Measured an English-label PDF baseline that recovered 19 of 69 invoice numbers and 18 of 69 totals across the multilingual test set.
- Tested a concurrent PostgreSQL approval race in which one invoice was approved and the second was blocked from exceeding the remaining order quantity.
- Evaluated Gemini on the 72 held-out synthetic invoices: 95.6% of ten key fields correct (674/705), with 100% on English, 99.6% on bilingual and 87.2% on Arabic documents.

Always say the invoices are synthetic and give the Arabic score with the overall one. The public demo replays recorded results and makes no live AI call.

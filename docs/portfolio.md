# Project card

Tasdeeq is an English and Arabic invoice review application with deterministic checks, two-way purchase order matching and independent approval. Its local browser test processed three recorded sample PDFs in one batch, corrected a discrepancy by keyboard, approved the invoice under a different role and downloaded Excel.

## CV bullets

- Generated 288 synthetic documents in 12 layouts and held out 72 documents from three complete layouts for evaluation.
- Measured an English-label PDF baseline that recovered 19 of 69 invoice numbers and 18 of 69 totals across the multilingual test set.
- Tested a concurrent PostgreSQL approval race in which one invoice was approved and the second was blocked from exceeding the remaining order quantity.

The recorded workflow and the text baseline provide no measurement of live Gemini performance.

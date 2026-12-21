# Why the invoice-number baseline scores 27.5%

On 21 December 2026 a fresh generation and scoring run reproduced **19 correct out of 69 scored**. This is a narrow PDF text-layer parser. The result says nothing about live Gemini accuracy. All documents are synthetic.

Each cell shows correct invoice numbers divided by scored invoice numbers. The generator produced 57 digital PDFs and 15 simulated JPEG scans on the three test layouts. Each layout includes a JPEG with a deliberately missing invoice number. In those three cases neither truth nor prediction contains a number. The scorer excludes them, as it does for other fields missing on both sides.

| Layout | English PDF | Arabic PDF | Bilingual PDF | English JPEG | Arabic JPEG | Bilingual JPEG | All |
|---|---:|---:|---:|---:|---:|---:|---:|
| 09 | 7/7 | 0/6 | 0/6 | 0/1 | 0/2 | 0/1 | 7/23 |
| 10 | 6/6 | 0/7 | 0/6 | 0/1 | 0/1 | 0/2 | 6/23 |
| 11 | 6/6 | 0/6 | 0/7 | 0/2 | 0/1 | 0/1 | 6/23 |
| Total | 19/19 | 0/19 | 0/19 | 0/4 | 0/4 | 0/4 | 19/69 |

**Digital PDFs scored 19/57 (33.3%).** The reader looks for the exact English field label at the beginning of a line and takes the next line as the value. English examples supply that pattern. Arabic examples use a translated label. Bilingual examples put the Arabic label between the English label and the value. For example, on development layout 00 the extracted text of 00-05.pdf joins the two labels and number onto one line. The regular expression cannot match it. Arabic text extraction can also reorder glyphs. The parser already fails at the label before digit normalization.

**Simulated scans scored 0/12.** The generator rasterizes these cases as JPEGs. There is no PDF text layer and the baseline has no OCR. These are simulated images, so this does not measure real phone-photo performance.

Across formats, English scored 19/23, Arabic 0/23 and bilingual 0/23. The one extra correct case in layout 09 comes from its extra digital English case. No scoring or denominator error was found for this field. The baseline is defined as an English label and newline parser. At the time of that run the dataset, parser, prompts and split were unchanged. The generator was corrected later, before any Gemini evaluation: Arabic-Indic dates and invoice numbers now print in reading order, and English or Arabic samples carry a notice only in their own language. The baseline counts above did not change. Develop any stronger parser on layouts 00–08 only.

## Reproduce

With the development dependencies and local database configuration from the README, run `python -m scripts.evaluate --refresh` followed by `python -m scripts.baseline_counts`. The second command reads the generated test manifest, verifies file digests and applies the existing baseline and field scorer. Neither command requests a live model.

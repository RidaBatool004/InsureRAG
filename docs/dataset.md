# Dataset Analysis and Parser Selection

## Dataset Overview

InsureRAG uses five insurance policy documents obtained from the UBL Insurers Policy Wordings repository. The dataset consists of 62 pages covering motor insurance, home insurance, personal accident insurance, domestic travel insurance and international travel insurance.

## Document Classification

Initial dataset inspection identified 42 pages containing directly extractable text and 20 image-only scanned pages. Conventional PDF text extraction was unsuccessful for the Home Insurance, Motor Insurance and Personal Accident Insurance documents, establishing the need for Optical Character Recognition (OCR).

## PDF Parser Comparison

PyMuPDF and pdfplumber were experimentally compared using the same five PDF documents on an Ubuntu development machine equipped with an Intel Core i5-8250U processor and 8 GB RAM.

| Metric | PyMuPDF | pdfplumber |
|---|---:|---:|
| Documents processed | 5 | 5 |
| Pages processed | 62 | 62 |
| Extracted characters | 102,226 | 75,695 |
| Execution time | 1.6215 seconds | 16.0572 seconds |
| Scanned pages identified | 20 | 20 |

PyMuPDF completed the inspection workload approximately 9.9 times faster than pdfplumber. Consequently, PyMuPDF was selected as the primary PDF parsing and page-rendering library.

However, character count alone does not establish extraction accuracy. Differences in whitespace, formatting, duplicated content and reading order require further examination. The experiment represents a preliminary single-run performance comparison.

## Selected Processing Approach

A hybrid document-processing pipeline was selected using PyMuPDF for native text extraction and page rendering, pdfplumber for digital table extraction, Tesseract for optical character recognition and OpenCV for image preprocessing.

This approach supports both digitally generated and scanned insurance documents while preserving page-level source references required for grounded answer generation.

## Data Source

UBL Insurers — Policy Wordings

https://ublinsurers.com/media/policy-wordings

Dataset integrity is maintained through SHA-256 document hashes recorded in the dataset manifest.

## Hybrid OCR Implementation

The initial dataset inspection identified 42 digitally generated pages and 20 scanned pages across five insurance policy documents.

A hybrid document extraction pipeline was implemented to support both document types while preserving page-level metadata.

### Extraction Strategy

1. PyMuPDF native text extraction is used for digitally generated PDF pages.
2. PyMuPDF integrated Tesseract OCR is used for scanned pages at 300 DPI.
3. When integrated OCR produces insufficient text, a background-removal fallback is applied.
4. The fallback uses green-channel extraction, Gaussian background estimation, image division, Otsu thresholding and Tesseract page segmentation mode 6.
5. Extracted text is retained with its document identifier, page number and extraction method for subsequent preprocessing and indexing.

### Experimental Results

| Extraction method | Pages successfully processed |
|---|---:|
| Native PyMuPDF extraction | 42 |
| Integrated Tesseract OCR | 16 |
| Background-removal OCR fallback | 4 |
| Failed extraction | 0 |
| Total | 62 |

The initial OCR implementation failed to recognize any text on page 7 of the Home Insurance Policy. The improved background-removal approach extracted 4,573 characters and 717 whitespace-delimited words from the same page.

The fallback strategy also successfully processed pages 8, 9 and 10 of the Home Insurance Policy.

All five original insurance documents were retained, preserving the original dataset snapshot.

The system achieved 100% page extraction coverage. However, this result does not establish perfect OCR accuracy. Manual verification of policy clauses, numerical values, exclusions and table relationships remains necessary before final indexing and evaluation.

## Evaluation questions

Each of the two members contributes 25 questions in `datasets/evaluation/`.

**Status:** `member_b.jsonl` holds Member B's 25 questions. `member_a.jsonl` and
`all_questions.jsonl` do not exist yet.

### Source documents

The PDFs go in `datasets/raw/` (gitignored, so each member needs a local copy).
They must be byte-identical to the files in `datasets/manifest.json` (SHA-256),
because structured tables are bound to those hashes. `document_id` is the ID in
the manifest.

| `document_id` | Content | Pages | Text layer |
|---|---|---:|---|
| `domestic_travel` | Domestic air travel | 19 | Yes |
| `motor` | Private car | 3 | No (scanned) |
| `personal_accident` | 24/7 Muhafiz accident | 3 | No (scanned) |
| `international_travel` | International travel | 23 | Yes |
| `home` | Home | 14 | No (scanned) |

Member B's questions do not use `home`.

`page` is the PDF page number, counting from 1. `section` is the heading as
printed, including its typos, without list numbering.

### Member B distribution

| IDs | Category | Count |
|---|---|---:|
| B001–B007 | `simple_factual` | 7 |
| B008–B012 | `complex_conditional` | 5 |
| B013–B017 | `cross_document` | 5 |
| B018–B020 | `exclusions_limitations` | 3 |
| B021–B022 | `unanswerable` | 2 |
| B023–B025 | `irrelevant` | 3 |

### Format

JSONL: one JSON object per line, not a JSON array. Shown here on several lines
for readability, with placeholder values:

```json
{
  "question_id": "B001",
  "category": "simple_factual",
  "question": "<question>",
  "reference_answer": "<manually verified answer>",
  "source_references": [
    {"document_id": "<document id>", "page": 1, "section": "<section>"}
  ],
  "answerable": true
}
```

`unanswerable` and `irrelevant` records have `"answerable": false` and
`"source_references": []`.

### Validation

```bash
uv run python scripts/validate_evaluation.py
```

The script checks structure, consistency and that each `document_id` is in the
manifest. Every reference answer, page number and section must be verified
manually against the source PDFs.

### Combining both members' files

Once `member_a.jsonl` exists, check its format and IDs, then run:

```bash
cat datasets/evaluation/member_a.jsonl datasets/evaluation/member_b.jsonl > datasets/evaluation/all_questions.jsonl
```

The combined file must contain 50 questions with unique IDs. Make sure
`member_a.jsonl` ends with a newline, or `cat` will join two records on one line.

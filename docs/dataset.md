# Dataset

## Evaluation questions

Each of the two members contributes 25 questions in `datasets/evaluation/`.

**Status:** `member_b.jsonl` holds Member B's 25 questions. `member_a.jsonl` and
`all_questions.jsonl` do not exist yet.

### Source documents

The PDFs go in `datasets/raw/` (gitignored, so each member needs a local copy).
There is no dataset manifest yet, so each `document_id` is the PDF filename
without `.pdf`. Both members must use the same IDs.

| `document_id` | Content | Pages | Text layer |
|---|---|---:|---|
| `Domestic-Air-Travel-Policy-Wording` | Domestic air travel | 19 | Yes |
| `Motor-Insurance-Policy-Wording` | Private car | 3 | No (scanned) |
| `Personal-Accident-Insurance-Policy-Wording` | 24/7 Muhafiz accident | 3 | No (scanned) |
| `Policy-Wording-ScheduleEx.-Countries` | International travel | 23 | Yes |

`Home-Insurance-Policy-Wording.pdf` is not used. The scanned PDFs need OCR
before a text-based ingestion step can retrieve anything from them.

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

The script checks structure and consistency only. Every reference answer, page
number and section must be verified manually against the source PDFs. Home
Insurance (a problematic scanned PDF) is not to be used unless the dataset
manifest explicitly approves it.

### Combining both members' files

Once `member_a.jsonl` exists, check its format and IDs, then run:

```bash
cat datasets/evaluation/member_a.jsonl datasets/evaluation/member_b.jsonl > datasets/evaluation/all_questions.jsonl
```

The combined file must contain 50 questions with unique IDs. Make sure
`member_a.jsonl` ends with a newline, or `cat` will join two records on one line.

# Error analysis

Run of 2026-12-10, all 50 questions. Scores per question are in
[results.csv](results.csv).

## Coverage

44 questions were collected before the LLM's daily token limit was reached. The
other six (A015, A016, A017, A020, A021, B014) were collected the same day with
the same code, models and retrieval settings. The 44-question results are kept
in [../history/2026-12-10_run1/rag_evaluation/](../history/2026-12-10_run1/rag_evaluation/).

| Measure (answerable questions) | 44 of 50 | 50 of 50 | scored on |
|---|---:|---:|---:|
| answer relevancy | 0.793 | 0.799 | 40 |
| faithfulness | 0.994 | 0.995 | 37 |
| context precision | 0.862 | 0.864 | 37 |
| context recall | 0.943 | 0.950 | 37 |
| answer correctness | 0.817 | 0.821 | 40 |

Relevancy and correctness include the three wrong abstentions as zero. The other
three metrics are only defined for questions that were answered.

## Wrong abstentions (3 of 40 answerable)

| ID | What happened | Cause |
|---|---|---|
| A013 | the vacancy condition was not found | **Retrieval, chunk level.** A chunk from the right page (home, p. 12) was retrieved, but not the one holding the clause. Page recall is 1.0 and overstates success here. |
| B015 | motor and domestic medical limits not compared | **Routing.** "domestic accidental medical hospitalization" is not recognised as the domestic travel policy, so only motor was searched. |
| B017 | two compensation limits not compared | **Generation.** Both relevant clauses were retrieved and the model still abstained. |

## Weak answers

| ID | Correctness | What happened |
|---|---:|---|
| B018 | 0.41 | The outpatient exclusion (domestic travel, p. 6) was not retrieved. The answer described what is covered from p. 5 and never said outpatient treatment is excluded. Retrieval miss. |

Answers that abstain correctly or that are right but worded differently from the
reference are not errors.

A020 scored 0.54 correctness with faithfulness 1.00 and context recall 1.00. The
answer says both things the reference says, then lists further exclusions from
the same clause. They are supported by the context but absent from the short
reference, so factual F1 counts them against it. This is a limit of the metric,
not a wrong answer.

## Unanswerable and irrelevant questions

All 10 were declined without citations. No unsupported answer was
produced. This is a small sample and does not show that the system cannot be
led to answer an unsupported question.

## A fault in the evaluation itself

The first judging pass cut each context at 1800 characters. Layout padding in
the extracted PDF text pushed real content past the cut, so some correct claims
were scored as unsupported (A002 had faithfulness 0 although "Rs. 700" is in its
context). Whitespace is now collapsed first, and the nine affected questions
were judged again.

## Suggested next fixes (not made)

1. Add the missing policy phrase for B015, or replace hand-written patterns with
   a classifier. Tuning more patterns against these questions would overfit them.
2. Rank chunks within a retrieved page, or retrieve more neighbours for clause
   lists (A013, B018).
3. Review the abstention instruction for comparisons where both sources are
   present (B017).

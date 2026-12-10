# Error analysis

Run of 2026-12-10, 44 of 50 questions. Scores per question are in
[results.csv](results.csv).

## What is missing

A015, A016, A017 and B014 (cross-document), A020 (exclusion) and A021
(unanswerable) were not collected after the router fix: the LLM's daily token
limit was reached. Their answers from **before** the fix are in
`before_router_fix.jsonl` and are not scored. Cross-document results therefore
rest on 6 of 10 questions and must not be read as final.

## Wrong abstentions (3 of 35 answerable)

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

## Unanswerable and irrelevant questions

All 9 collected were declined without citations. No unsupported answer was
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

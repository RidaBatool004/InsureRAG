# Automated RAG evaluation

Results: [summary.md](summary.md) · per question: [results.csv](results.csv),
[results.json](results.json) · run settings: [config.json](config.json).
Raw model outputs: `answers.jsonl`, `judgments.jsonl`.

## What is evaluated

The running system, through `POST /api/v1/query` with `include_contexts: true`,
so the scored contexts are exactly the ones the LLM received. The runner refuses
to record simulated (mock) answers.

Dataset: `datasets/evaluation/evaluation_dataset.jsonl`, 50 questions.

| Category | Questions |
|---|---:|
| simple_factual | 15 |
| complex_conditional | 10 |
| cross_document | 10 |
| exclusions | 5 |
| unanswerable | 5 |
| irrelevant | 5 |

Reference answers were checked by AI review against the policy pages (twice:
once when the dataset was built, once before this evaluation). Rida and Khadija
then approved 49 of them in the [review sheet](#human-review-approved); A013
still needs checking against the source. The dataset's own
`manually_verified: false` flags have not been changed.

## Metrics

The definitions follow Ragas. The code is `evaluation/rag_metrics.py`
(arithmetic, unit tested) and `evaluation/judge.py` (model judgments). The
Ragas package itself is not used: it would add a large dependency tree and many
model calls per question, which the rate limit below does not allow.

| Metric | Meaning |
|---|---|
| answer relevancy | Mean embedding similarity between the question and three questions the judge derives from the answer; 0 if the answer is evasive. |
| faithfulness | Share of claims in the answer that the retrieved contexts support. |
| context precision | Average precision of the contexts the judge marks useful: high when useful contexts rank first. |
| context recall | Share of reference-answer claims found in the contexts. |
| answer correctness | 0.75 × factual F1 against the reference + 0.25 × embedding similarity. |
| page recall | Share of expected (document, page) pairs among the retrieved contexts. No model involved. |
| latency | Gateway time for the request, excluding the runner's rate-limit pauses. |

The judge is `openai/gpt-oss-120b`, a different and larger model than the
generator `openai/gpt-oss-20b`. It makes one call per question, temperature 0.
In the judge prompt, runs of whitespace in each chunk are collapsed and the
text is cut at 6000 characters; no chunk in this run was long enough to be cut.
An earlier pass cut at 1800 characters before collapsing, which hid text from the
judge in nine questions; those were judged again.

## Abstention

Scored separately, because abstaining is not automatically right:

- unanswerable and irrelevant questions: abstaining is correct, answering is an
  `unsupported_answer`;
- answerable questions: abstaining is a `false_abstention`, and scores 0 for
  answer relevancy and correctness. Faithfulness and the context metrics are
  left empty for it.

## Human review (approved)

[human_review.csv](human_review.csv) has one row per question: question,
reference answer, generated answer, retrieved evidence, citations and ratings.
**Human approved on 2026-12-10:** Rida approved A001 to A025 and Khadija
approved B001 to B025. Approval includes the low ratings; it does not mean every
answer is correct.

| Rating (1 to 5, 50 rows) | Mean | Rows below 5 |
|---|---:|---:|
| correctness | 4.66 | 6 |
| faithfulness | 4.94 | 3 |
| relevancy | 4.74 | 4 |

49 reference answers are marked acceptable and one (A013) as needing a check
against the source document. The three wrong abstentions (A013, B015, B017) are
rated 1 for correctness.

## Limitations

- An LLM judge makes mistakes, and its scores vary a little between runs.
- Scores are for one run of a non-deterministic generator.
- Some latencies include the LLM client waiting out the provider's per-minute
  token limit inside the request (retries with back-off). Those values describe
  this free-tier account, not the pipeline's compute time.
- Groq's free tier allows about 8000 tokens a minute, so a full run takes about
  half an hour and a daily cap can interrupt it (all steps resume).
- The router was extended after this dataset exposed unrecognised policy names
  in cross-document questions (see [Router fix](#router-fix)). The retrieval
  numbers for those questions are therefore not from a held-out test.

## Router fix

The first collection showed false abstentions on cross-document questions.
Cause: phrases such as "insured car", "private car", "motor accident" and
"home burglary endorsement" did not identify a policy, so retrieval filtered to
the other policy only. The patterns in `services/retrieval/document_router.py`
were extended and the nine affected questions were collected again. Their
answers from before the fix are kept in `before_router_fix.jsonl`.

## Reproduce

```bash
docker compose up -d                       # real mode, GROQ_API_KEY in .env
rm docs/experiments/rag_evaluation/{answers,judgments}.jsonl   # fresh run only
uv run python evaluation/run_rag_evaluation.py collect
uv run python evaluation/run_rag_evaluation.py judge
uv run python evaluation/run_rag_evaluation.py report
```

Judge settings: `JUDGE_API_KEY` (defaults to `GROQ_API_KEY`), `JUDGE_BASE_URL`,
`JUDGE_MODEL`, `JUDGE_TPM`. Any OpenAI-compatible endpoint works.

"""RAG quality metrics, following the Ragas definitions.

The language-model judgments come from evaluation/judge.py. Everything here is
plain arithmetic over those judgments, so it can be unit tested offline.
"""

import math

# Ragas weights factual overlap and semantic similarity this way.
FACTUAL_WEIGHT = 0.75


def ratio(flags):
    """Share of true values, or None when there is nothing to judge."""
    flags = list(flags)
    return sum(map(bool, flags)) / len(flags) if flags else None


def context_precision(relevant):
    """Mean precision@k over the ranks k that hold a relevant context.

    High when relevant contexts are ranked above irrelevant ones.
    """
    hits = 0
    total = 0.0
    for rank, flag in enumerate(relevant, start=1):
        if flag:
            hits += 1
            total += hits / rank
    return total / hits if hits else 0.0


def cosine(a, b):
    norm = math.sqrt(sum(x * x for x in a)) * math.sqrt(sum(y * y for y in b))
    return sum(x * y for x, y in zip(a, b, strict=True)) / norm if norm else 0.0


def factual_f1(true_positive, false_positive, false_negative):
    if not true_positive:
        return 0.0
    return true_positive / (
        true_positive + 0.5 * (false_positive + false_negative)
    )


def answer_correctness(answer_claims, reference_claims, similarity):
    """Weighted factual F1 and semantic similarity to the reference answer."""
    matched = sum(bool(c.get("matches_reference")) for c in answer_claims)
    missed = sum(not c.get("in_answer") for c in reference_claims)
    f1 = factual_f1(matched, len(answer_claims) - matched, missed)
    return FACTUAL_WEIGHT * f1 + (1 - FACTUAL_WEIGHT) * max(0.0, similarity)


def answer_relevancy(question_vector, generated_vectors, noncommittal):
    """Similarity between the question and questions the answer would answer."""
    if noncommittal or not generated_vectors:
        return 0.0
    scores = [cosine(question_vector, v) for v in generated_vectors]
    return max(0.0, sum(scores) / len(scores))


def abstention_report(records):
    """Abstention is scored on its own: abstaining is not automatically right.

    records: dicts with `answerable` (bool) and `abstained` (bool).
    """
    should_answer = [r for r in records if r["answerable"]]
    should_abstain = [r for r in records if not r["answerable"]]
    false_abstentions = sum(r["abstained"] for r in should_answer)
    correct_abstentions = sum(r["abstained"] for r in should_abstain)
    correct = len(should_answer) - false_abstentions + correct_abstentions
    return {
        "answerable": len(should_answer),
        "false_abstentions": false_abstentions,
        "unanswerable_or_irrelevant": len(should_abstain),
        "correct_abstentions": correct_abstentions,
        "unsupported_answers": len(should_abstain) - correct_abstentions,
        "accuracy": correct / len(records) if records else None,
    }


def mean(values):
    values = [v for v in values if v is not None]
    return sum(values) / len(values) if values else None

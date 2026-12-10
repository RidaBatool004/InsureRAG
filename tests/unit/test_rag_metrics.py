import pytest

from evaluation.rag_metrics import (
    abstention_report,
    answer_correctness,
    answer_relevancy,
    context_precision,
    cosine,
    factual_f1,
    mean,
    ratio,
)


def test_context_precision_rewards_relevant_contexts_ranked_first():
    assert context_precision([True, False]) == 1.0
    assert context_precision([False, True]) == 0.5
    assert context_precision([True, False, True]) == pytest.approx((1 + 2 / 3) / 2)
    assert context_precision([False, False]) == 0.0


def test_ratio_and_mean_skip_what_cannot_be_judged():
    assert ratio([]) is None
    assert ratio([True, False]) == 0.5
    assert mean([1.0, None, 0.0]) == 0.5
    assert mean([None]) is None


def test_cosine():
    assert cosine([1, 0], [1, 0]) == pytest.approx(1.0)
    assert cosine([1, 0], [0, 1]) == 0.0
    assert cosine([0, 0], [1, 0]) == 0.0


def test_factual_f1():
    assert factual_f1(0, 3, 3) == 0.0
    assert factual_f1(2, 0, 0) == 1.0
    assert factual_f1(1, 1, 1) == 0.5


def test_answer_correctness_weights_facts_over_similarity():
    right = [{"matches_reference": True}]
    reference = [{"in_answer": True}]
    assert answer_correctness(right, reference, 1.0) == pytest.approx(1.0)
    wrong = [{"matches_reference": False}]
    missed = [{"in_answer": False}]
    assert answer_correctness(wrong, missed, 0.8) == pytest.approx(0.2)


def test_noncommittal_answers_have_no_relevancy():
    assert answer_relevancy([1, 0], [[1, 0]], noncommittal=True) == 0.0
    assert answer_relevancy([1, 0], [], noncommittal=False) == 0.0
    assert answer_relevancy([1, 0], [[1, 0], [0, 1]], False) == pytest.approx(0.5)


def test_abstention_is_not_automatically_correct():
    report = abstention_report([
        {"answerable": True, "abstained": True},
        {"answerable": True, "abstained": False},
        {"answerable": False, "abstained": True},
        {"answerable": False, "abstained": False},
    ])
    assert report["false_abstentions"] == 1
    assert report["correct_abstentions"] == 1
    assert report["unsupported_answers"] == 1
    assert report["accuracy"] == 0.5

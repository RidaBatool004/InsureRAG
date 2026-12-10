from unittest.mock import Mock
import pytest
from pydantic import ValidationError
from services.retrieval.schemas import Query
from services.retrieval import engine
from services.retrieval.candidate_search import select_balanced_results
from services.retrieval.document_router import comparison_subject, detect_documents

VECTOR = [1.0] + [0.0] * 383


def test_invalid_vector():
    with pytest.raises(ValidationError):
        Query(vector=[0.0] * 384)


def test_invalid_budget():
    with pytest.raises(ValidationError):
        Query(vector=VECTOR, question='test', top_k=5, candidate_k=2)


def test_router():
    assert detect_documents('Compare domestic air travel and international travel insurance') == ['domestic_travel', 'international_travel']
    assert detect_documents('personal accident insurance policy') == ['personal_accident']


def test_dense_compatibility(monkeypatch):
    search = Mock(return_value=[{'chunk_id': 'a', 'text': 'sample', 'score': .8, 'document_id': 'home'}])
    monkeypatch.setattr(engine, 'search_candidates', search)
    result = engine.retrieve_contexts(Mock(), 'test', Query(vector=VECTOR))
    assert result['retrieval_mode'] == 'dense'
    assert result['chunks'][0]['score'] == .8
    assert search.call_args.kwargs['candidate_k'] == 5


def test_advanced_neighbor_nullable_score(monkeypatch):
    row = {'chunk_id': 'a', 'text': 'home insurance exclusions', 'score': .8, 'document_id': 'home'}
    monkeypatch.setattr(engine, 'search_candidates', Mock(return_value=[row]))
    monkeypatch.setattr(engine, 'expand_contexts', Mock(return_value=[row, {**row, 'chunk_id': 'b', 'score': None, 'retrieval_reason': 'neighbor', 'parent_chunk_id': 'a'}]))
    result = engine.retrieve_contexts(Mock(), 'test', Query(vector=VECTOR, question='home insurance exclusions'))
    assert result['routed_documents'] == ['home']
    assert result['retrieval_mode'] == 'advanced'
    assert result['chunks'][1]['score'] is None
    assert result['chunks'][1]['parent_chunk_id'] == 'a'


def _ranked(*rows):
    return [
        {'chunk_id': f'{d}{i}', 'document_id': d, 'score': 1 - n / 100, 'text': ''}
        for n, (d, i) in enumerate(rows)
    ]


def test_single_policy_selection_is_unchanged():
    ranked = _ranked(*[('motor', i) for i in range(8)])
    assert select_balanced_results(ranked, ['motor'], 5) == ranked[:5]


def test_comparison_gives_each_policy_its_own_share():
    # One policy dominates the ranking, as in the arm-loss comparison.
    ranked = _ranked(*[('a', i) for i in range(10)], *[('b', i) for i in range(5)])
    chosen = [c['chunk_id'] for c in select_balanced_results(ranked, ['a', 'b'], 5)]
    assert chosen == ['a0', 'b0', 'a1', 'b1', 'a2', 'b2', 'a3', 'b3', 'a4', 'b4']


def test_comparison_selection_respects_the_total_budget():
    ranked = _ranked(*[(d, i) for d in 'abc' for i in range(6)])
    chosen = select_balanced_results(ranked, ['a', 'b', 'c'], 5)
    assert [c['document_id'] for c in chosen].count('c') == 4 and len(chosen) == 12
    capped = select_balanced_results(ranked, ['a', 'b'], 5, max_results=5)
    assert len(capped) == 5 and {c['document_id'] for c in capped} == {'a', 'b'}


def test_comparison_subject_drops_policy_names():
    question = ('Compare compensation for loss of an arm under domestic travel '
                'and international travel insurance.')
    subject = comparison_subject(question, ['domestic_travel', 'international_travel'])
    assert 'loss of an arm' in subject
    assert 'travel' not in subject and 'Compare' not in subject


@pytest.mark.parametrize("question, expected", [
    ("Compare flood cover for an insured car with the home insurance clause",
     ["motor", "home"]),
    ("Compare notice of a motor accident and a standalone personal accident claim",
     ["motor", "personal_accident"]),
    ("Compare theft under motor insurance and the home burglary endorsement",
     ["motor", "home"]),
    ("Compare cancellation in the private car and standalone personal accident policies",
     ["motor", "personal_accident"]),
    ("Compare the domestic and international travel policies",
     ["domestic_travel", "international_travel"]),
    ("A home insured under the burglary endorsement is vacant", ["home"]),
    ("Is a motorcycle accident covered?", []),
])
def test_natural_policy_names_are_detected(question, expected):
    assert sorted(detect_documents(question)) == sorted(expected)


def test_comparison_subject_keeps_the_topic_words():
    subject = comparison_subject(
        "Compare theft under the home burglary endorsement and a motor accident",
        ["home", "motor"],
    )
    assert "burglary" in subject and "accident" in subject

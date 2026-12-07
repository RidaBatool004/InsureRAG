from unittest.mock import Mock
import pytest
from pydantic import ValidationError
from services.retrieval.schemas import Query
from services.retrieval import engine
from services.retrieval.document_router import detect_documents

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

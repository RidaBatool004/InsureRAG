from services.gateway.mock_data import (
    retrieve_mock_contexts
)


def test_motor_context():

    result = retrieve_mock_contexts(
        "Does motor insurance cover flooding?"
    )

    assert len(result) == 1

    assert result[0]["document_id"] == (
        "synthetic-motor"
    )


def test_travel_context():

    result = retrieve_mock_contexts(
        "Does travel insurance cover medical expenses?"
    )

    assert len(result) == 1

    assert result[0]["document_id"] == (
        "synthetic-travel"
    )


def test_irrelevant_question():

    result = retrieve_mock_contexts(
        "What is the price of Bitcoin?"
    )

    assert result == []
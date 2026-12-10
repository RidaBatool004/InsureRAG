MOCK_CHUNKS = [
    {
        "chunk_id": "mock-doc-1-p3-c1",
        "document_id": "mock-doc-1",
        "document_name": "Sample Health Policy.pdf",
        "page": 3,
        "section": "Coverage",
        "text": (
            "The policy covers inpatient hospitalization, including "
            "room charges, surgery, and physician fees, up to the "
            "sum insured stated in the policy schedule."
        ),
        "score": 0.91,
        "source_url": None
    },
    {
        "chunk_id": "mock-doc-1-p7-c2",
        "document_id": "mock-doc-1",
        "document_name": "Sample Health Policy.pdf",
        "page": 7,
        "section": "Exclusions",
        "text": (
            "The insurer is not liable for pre-existing conditions "
            "during the first 24 months of continuous coverage, "
            "or for cosmetic procedures unless medically necessary."
        ),
        "score": 0.84,
        "source_url": None
    },
    {
        "chunk_id": "mock-doc-1-p10-c1",
        "document_id": "mock-doc-1",
        "document_name": "Sample Health Policy.pdf",
        "page": 10,
        "section": "Claims",
        "text": (
            "Claims must be notified within 48 hours of "
            "hospitalization and the completed claim form submitted "
            "within 30 days of discharge."
        ),
        "score": 0.78,
        "source_url": None
    }
]


MOTOR_CHUNKS = [
    {
        "chunk_id": "synthetic-motor-p4-c1",
        "document_id": "synthetic-motor",
        "document_name": "Sample Motor Policy.pdf",
        "page": 4,
        "section": "Own Damage",
        "text": (
            "Own damage cover includes loss or damage to the insured "
            "vehicle caused by fire, theft, flood, earthquake, or "
            "accidental collision, subject to the policy deductible."
        ),
        "score": 0.89,
        "source_url": None
    }
]

TRAVEL_CHUNKS = [
    {
        "chunk_id": "synthetic-travel-p2-c1",
        "document_id": "synthetic-travel",
        "document_name": "Sample Travel Policy.pdf",
        "page": 2,
        "section": "Medical Expenses",
        "text": (
            "Emergency medical expenses incurred abroad, including "
            "hospitalization and evacuation, are covered up to the "
            "limit stated in the travel policy schedule."
        ),
        "score": 0.88,
        "source_url": None
    }
]

# Checked in order; first topic with a matching keyword wins.
TOPICS = [
    (("motor", "car", "vehicle", "flood", "collision"), MOTOR_CHUNKS),
    (("travel", "trip", "baggage", "flight"), TRAVEL_CHUNKS),
    (
        (
            "health", "hospital", "claim", "pre-existing",
            "surgery", "exclusion",
        ),
        MOCK_CHUNKS,
    ),
]


def retrieve_mock_contexts(question: str) -> list[dict]:
    q = question.lower()
    for keywords, chunks in TOPICS:
        if any(k in q for k in keywords):
            return [dict(chunk) for chunk in chunks]
    return []

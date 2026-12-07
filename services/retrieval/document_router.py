import re


POLICY_PATTERNS = {
    "domestic_travel": [
        r"\bdomestic air travel\b",
        r"\bdomestic travel\b",
        r"\bdomestic flight\b",
    ],

    "international_travel": [
        r"\binternational travel\b",
        r"\binternational insured trip\b",
        r"\binternational trip\b",
        r"\boverseas travel\b",
    ],

    "motor": [
        r"\bmotor insurance\b",
        r"\bmotor vehicle\b",
        r"\bvehicle insurance\b",
        r"\bcar insurance\b",
    ],

    "home": [
        r"\bhome insurance\b",
        r"\bhouse insurance\b",
        r"\bhome insurance policy\b",
    ],

    "personal_accident": [
        r"\bpersonal accident insurance\b",
        r"\bstandalone personal accident\b",
        r"\bpersonal accident policy\b",
    ]
}


def detect_documents(question):

    question = question.lower()

    matches = []

    for document_id, patterns in POLICY_PATTERNS.items():

        if any(
            re.search(pattern, question)
            for pattern in patterns
        ):

            matches.append(document_id)

    return matches
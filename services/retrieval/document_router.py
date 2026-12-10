import re


POLICY_PATTERNS = {
    "domestic_travel": [
        r"\bdomestic air travel\b",
        r"\bdomestic travel\b",
        r"\bdomestic flight\b",
        r"\bdomestic(?= (and|or) international (air )?travel\b)",
    ],

    "international_travel": [
        r"\binternational travel\b",
        r"\binternational insured trip\b",
        r"\binternational trip\b",
        r"\boverseas travel\b",
        r"\binternational(?= (and|or) domestic (air )?travel\b)",
    ],

    "motor": [
        r"\bmotor insurance\b",
        r"\bmotor vehicle\b",
        r"\bvehicle insurance\b",
        r"\bcar insurance\b",
        r"\bprivate car\b",
        r"\binsured (car|vehicle)\b",
        r"\bmotor(?= (accident|policy|claim)\b)",
    ],

    "home": [
        r"\bhome insurance\b",
        r"\bhouse insurance\b",
        r"\bhome insurance policy\b",
        r"\bhome insured\b",
        r"\binsured (home|house)\b",
        r"\bhome(?= burglary\b)",
        r"(?<=\bburglary )endorsement\b",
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


# Words that say "compare these" but describe no policy content.
COMPARISON_WORDS = r"\b(compare|compared|comparison|versus|vs|policy|policies|insurance)\b"


def comparison_subject(question, document_ids):
    """
    The question without the policy names, for ranking within each policy.

    Once candidates are filtered to a policy, its name no longer tells two
    chunks apart, yet it inflates the lexical score of general clauses that
    repeat it.
    """
    subject = question
    for document_id in document_ids:
        for pattern in POLICY_PATTERNS[document_id]:
            subject = re.sub(pattern, " ", subject, flags=re.IGNORECASE)
    subject = re.sub(COMPARISON_WORDS, " ", subject, flags=re.IGNORECASE)
    return " ".join(subject.split()) or question

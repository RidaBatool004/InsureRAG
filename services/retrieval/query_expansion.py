import re


EXPANSIONS = {
    r"\bexclusions?\b": (
        "exceptions excluded "
        "does not cover "
        "shall not be liable "
        "not covered "
        "not payable "
        "special conditions"
    ),

    r"\bmaximum duration\b": (
        "covered trip "
        "must not exceed "
        "period of coverage"
    ),

    r"\bdepreciation\b": (
        "age of vehicle "
        "rates of depreciation "
        "replacements"
    ),

    r"\bcompensation\b": (
        "indemnity percentage "
        "sum insured payable"
    )
}


def expand_query(question: str) -> str:

    additions = []

    for pattern, expansion in EXPANSIONS.items():

        if re.search(
            pattern,
            question,
            flags=re.IGNORECASE
        ):

            additions.append(expansion)

    return " ".join(
        [question] + additions
    )
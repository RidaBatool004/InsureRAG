"""Validate the structure of Member B's evaluation questions.

Checks structure and consistency only. It does not verify that any question,
reference answer, page number or section matches the source PDFs.

Usage:
    uv run python scripts/validate_evaluation.py
"""

import json
import sys
from collections import Counter
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
DEFAULT_PATH = ROOT / "datasets/evaluation/member_b.jsonl"
MANIFEST = ROOT / "datasets/manifest.json"
DOCUMENT_IDS = {
    document["document_id"]
    for document in json.loads(MANIFEST.read_text(encoding="utf-8"))["documents"]
}

REQUIRED_FIELDS = (
    "question_id",
    "category",
    "question",
    "reference_answer",
    "source_references",
    "answerable",
)
# Review and provenance metadata added in dataset v2.
OPTIONAL_FIELDS = (
    "manually_verified",
    "verification_status",
    "dataset_version",
    "reviewed_by",
    "dataset_owner",
    "llm_reviewed",
    "review_method",
    "tags",
)
REFERENCE_FIELDS = ("document_id", "page", "section")

# category -> (first ID number, last ID number)
CATEGORY_RANGES = {
    "simple_factual": (1, 7),
    "complex_conditional": (8, 12),
    "cross_document": (13, 17),
    "exclusions_limitations": (18, 20),
    "unanswerable": (21, 22),
    "irrelevant": (23, 25),
}
NOT_ANSWERABLE = {"unanswerable", "irrelevant"}

EXPECTED_CATEGORIES = {
    f"B{number:03d}": category
    for category, (first, last) in CATEGORY_RANGES.items()
    for number in range(first, last + 1)
}
EXPECTED_COUNTS = Counter(EXPECTED_CATEGORIES.values())


def _is_text(value: object) -> bool:
    return isinstance(value, str) and bool(value.strip())


def _check_reference(reference: object, label: str) -> list[str]:
    if not isinstance(reference, dict):
        return [f"{label}: must be a JSON object"]

    errors = [
        f"{label}: missing '{field}'"
        for field in REFERENCE_FIELDS
        if field not in reference
    ]
    for field in ("document_id", "section"):
        if field in reference and not _is_text(reference[field]):
            errors.append(f"{label}: '{field}' must be a non-empty string")
    document_id = reference.get("document_id")
    if _is_text(document_id) and document_id not in DOCUMENT_IDS:
        errors.append(f"{label}: '{document_id}' is not in the dataset manifest")
    if "page" in reference:
        page = reference["page"]
        if type(page) is not int or page < 1:
            errors.append(f"{label}: 'page' must be a positive integer")
    return errors


def _check_record(record: dict, where: str) -> list[str]:
    errors = [
        f"{where}: missing field '{field}'"
        for field in REQUIRED_FIELDS
        if field not in record
    ]
    errors += [
        f"{where}: unexpected field '{field}'"
        for field in record
        if field not in REQUIRED_FIELDS + OPTIONAL_FIELDS
    ]

    for field in ("question_id", "question", "reference_answer"):
        if field in record and not _is_text(record[field]):
            errors.append(f"{where}: '{field}' must be a non-empty string")

    category = record.get("category")
    # Dataset v2 names this category "exclusions".
    category = "exclusions_limitations" if category == "exclusions" else category
    known = isinstance(category, str) and category in CATEGORY_RANGES
    if "category" in record and not known:
        errors.append(f"{where}: unknown category {category!r}")

    question_id = record.get("question_id")
    if known and isinstance(question_id, str):
        expected = EXPECTED_CATEGORIES.get(question_id)
        if expected and expected != category:
            errors.append(
                f"{where}: category is '{category}', expected '{expected}'"
            )

    answerable = record.get("answerable")
    if "answerable" in record and not isinstance(answerable, bool):
        errors.append(f"{where}: 'answerable' must be true or false")
    elif known and isinstance(answerable, bool) and answerable == (
        category in NOT_ANSWERABLE
    ):
        wanted = "false" if category in NOT_ANSWERABLE else "true"
        errors.append(f"{where}: '{category}' requires answerable={wanted}")

    if "source_references" not in record:
        return errors
    references = record["source_references"]
    if not isinstance(references, list):
        errors.append(f"{where}: 'source_references' must be a list")
        return errors

    for index, reference in enumerate(references, start=1):
        errors += _check_reference(reference, f"{where}, source reference {index}")

    not_answerable = answerable is False or (known and category in NOT_ANSWERABLE)
    if not_answerable and references:
        errors.append(f"{where}: 'source_references' must be empty")
    if answerable is True and not references:
        errors.append(f"{where}: answerable question needs a source reference")

    if category == "cross_document":
        documents = {
            reference["document_id"]
            for reference in references
            if isinstance(reference, dict) and _is_text(reference.get("document_id"))
        }
        if len(documents) < 2:
            errors.append(f"{where}: cross_document needs at least two documents")

    return errors


def validate(path: Path) -> tuple[list[dict], list[str]]:
    """Return the parsed records and a list of validation errors."""
    if not path.is_file():
        return [], [f"Evaluation file not found: {path}"]

    records: list[dict] = []
    errors: list[str] = []
    first_seen: dict[str, int] = {}

    for number, line in enumerate(path.read_text(encoding="utf-8").split("\n"), 1):
        if not line.strip():
            continue
        try:
            record = json.loads(line)
        except json.JSONDecodeError as exc:
            errors.append(f"Line {number}: invalid JSON ({exc.msg})")
            continue
        if not isinstance(record, dict):
            errors.append(f"Line {number}: record must be a JSON object")
            continue

        records.append(record)
        question_id = record.get("question_id")
        where = f"Line {number}"
        if _is_text(question_id):
            where += f" ({question_id})"
            if question_id in first_seen:
                errors.append(
                    f"{where}: duplicate question_id, "
                    f"first used on line {first_seen[question_id]}"
                )
            first_seen.setdefault(question_id, number)
        errors += _check_record(record, where)

    if len(records) != len(EXPECTED_CATEGORIES):
        errors.append(
            f"Expected {len(EXPECTED_CATEGORIES)} records, found {len(records)}"
        )

    missing = sorted(set(EXPECTED_CATEGORIES) - set(first_seen))
    if missing:
        errors.append(f"Missing question IDs: {', '.join(missing)}")
    unexpected = sorted(set(first_seen) - set(EXPECTED_CATEGORIES))
    if unexpected:
        errors.append(f"Unexpected question IDs: {', '.join(unexpected)}")

    counts = Counter(
        "exclusions_limitations"
        if record["category"] == "exclusions" else record["category"]
        for record in records
        if isinstance(record.get("category"), str)
    )
    for category, expected_count in EXPECTED_COUNTS.items():
        if counts[category] != expected_count:
            errors.append(
                f"Category '{category}': expected {expected_count}, "
                f"found {counts[category]}"
            )

    return records, errors


def main() -> int:
    path = Path(sys.argv[1]) if len(sys.argv) > 1 else DEFAULT_PATH
    records, errors = validate(path)

    if errors:
        print("Evaluation JSONL validation failed:", file=sys.stderr)
        for error in errors:
            print(f"  - {error}", file=sys.stderr)
        return 1

    print(f"Total questions: {len(records)}")
    print(f"Unique IDs: {len({record['question_id'] for record in records})}")
    print("Evaluation JSONL validation passed.")
    return 0


if __name__ == "__main__":
    sys.exit(main())

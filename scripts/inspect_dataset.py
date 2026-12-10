import hashlib
import json
from pathlib import Path
from time import perf_counter

import pymupdf
import pdfplumber

import logging

logging.getLogger("pdfminer.pdffont").setLevel(
    logging.ERROR
)


RAW_DIR = Path("datasets/raw")
PROCESSED_DIR = Path("datasets/processed")

MIN_TEXT_LENGTH = 50

SOURCE_PAGE = (
    "https://ublinsurers.com/media/policy-wordings"
)

DOCUMENT_IDS = {
    "Domestic-Air-Travel-Policy-Wording.pdf":
        "domestic_travel",

    "Home-Insurance-Policy-Wording.pdf":
        "home",

    "Motor-Insurance-Policy-Wording.pdf":
        "motor",

    "Personal-Accident-Insurance-Policy-Wording.pdf":
        "personal_accident",

    "Policy-Wording-ScheduleEx.-Countries.pdf":
        "international_travel",
}


def inspect_pymupdf(path):

    start = perf_counter()

    pages = []

    with pymupdf.open(path) as document:

        for number, page in enumerate(document, start=1):

            text = page.get_text(sort=True).strip()

            pages.append({
                "page": number,
                "characters": len(text),
                "image_count": len(page.get_images()),
                "needs_ocr_review": len(text) < MIN_TEXT_LENGTH
            })

    return {
        "total_pages": len(pages),
        "total_characters": sum(
            p["characters"] for p in pages
        ),
        "potential_ocr_pages": [
            p["page"] for p in pages
            if p["needs_ocr_review"]
        ],
        "elapsed_seconds": round(
            perf_counter() - start, 4
        ),
        "pages": pages
    }


def inspect_pdfplumber(path):

    start = perf_counter()

    pages = []

    with pdfplumber.open(path) as document:

        for number, page in enumerate(
            document.pages, start=1
        ):

            text = (page.extract_text() or "").strip()

            pages.append({
                "page": number,
                "characters": len(text),
                "needs_ocr_review": len(text) < MIN_TEXT_LENGTH
            })

    return {
        "total_pages": len(pages),
        "total_characters": sum(
            p["characters"] for p in pages
        ),
        "potential_ocr_pages": [
            p["page"] for p in pages
            if p["needs_ocr_review"]
        ],
        "elapsed_seconds": round(
            perf_counter() - start, 4
        ),
        "pages": pages
    }


def main():

    PROCESSED_DIR.mkdir(
        parents=True, exist_ok=True
    )

    paths = sorted(RAW_DIR.glob("*.pdf"))

    if not paths:
        raise FileNotFoundError(
            "No PDFs found in datasets/raw/"
        )

    manifest = []
    inspection_report = []

    for path in paths:

        print("\n" + "=" * 65)
        print(path.name)
        print("=" * 65)

        file_hash = hashlib.sha256(
            path.read_bytes()
        ).hexdigest()

        fitz_result = inspect_pymupdf(path)

        plumber_result = inspect_pdfplumber(path)

        manifest.append({
            "document_id": DOCUMENT_IDS.get(
                path.name, path.stem
            ),
            "filename": path.name,
            "sha256": file_hash,
            "page_count": fitz_result["total_pages"],
            "size_bytes": path.stat().st_size,
            "source_page": SOURCE_PAGE
        })

        inspection_report.append({
            "filename": path.name,
            "pymupdf": fitz_result,
            "pdfplumber": plumber_result
        })

        print("Pages:", fitz_result["total_pages"])

        print("\nPyMuPDF:")
        print("Characters:",
              fitz_result["total_characters"])
        print("Potential OCR pages:",
              fitz_result["potential_ocr_pages"])
        print("Time:",
              fitz_result["elapsed_seconds"])

        print("\npdfplumber:")
        print("Characters:",
              plumber_result["total_characters"])
        print("Potential OCR pages:",
              plumber_result["potential_ocr_pages"])
        print("Time:",
              plumber_result["elapsed_seconds"])

    dataset_manifest = {
        "dataset_name": "UBL Insurance Policy Wordings",
        "dataset_version": "v1",
        "total_documents": len(manifest),
        "total_pages": sum(
            doc["page_count"] for doc in manifest
        ),
        "documents": manifest
    }

    Path("datasets/manifest.json").write_text(
        json.dumps(dataset_manifest, indent=2),
        encoding="utf-8"
    )

    (
        PROCESSED_DIR / "dataset_inspection.json"
    ).write_text(
        json.dumps(inspection_report, indent=2),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)

    print(
        "Total documents:",
        dataset_manifest["total_documents"]
    )

    print(
        "Total pages:",
        dataset_manifest["total_pages"]
    )

    print("Manifest and inspection report created.")


if __name__ == "__main__":
    main()
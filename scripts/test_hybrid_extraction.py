import json

from pathlib import Path
from time import perf_counter

import pymupdf

from services.ingestion.ocr import extract_ocr


RAW_DIR = Path("datasets/raw")

OUTPUT_DIR = Path(
    "datasets/processed/hybrid_extraction"
)

MIN_TEXT_LENGTH = 50


def process_document(path):

    print("\n" + "=" * 65)
    print("Document:", path.name)
    print("=" * 65)

    document_dir = OUTPUT_DIR / path.stem

    document_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    results = []

    with pymupdf.open(path) as document:

        for page_number, page in enumerate(
            document,
            start=1
        ):

            start = perf_counter()

            record = {
                "page": page_number,
                "manually_verified": False
            }

            output_file = (
                document_dir
                / f"page_{page_number:03d}.txt"
            )

            try:

                native_text = page.get_text(
                    "text",
                    sort=True
                ).strip()

                if len(native_text) >= MIN_TEXT_LENGTH:

                    text = native_text

                    method = "native"

                    requires_review = False

                else:

                    result = extract_ocr(page)

                    text = result["text"]

                    method = result["method"]

                    requires_review = True

                output_file.write_text(
                    text,
                    encoding="utf-8"
                )

                record.update({
                    "status": "extracted",
                    "extraction_method": method,
                    "characters": len(text),
                    "words": len(text.split()),
                    "requires_review": requires_review
                })

            except Exception as error:

                # Prevent old results from a previous
                # execution being mistaken for new ones.
                output_file.unlink(missing_ok=True)

                record.update({
                    "status": "failed",
                    "error": str(error),
                    "characters": 0,
                    "words": 0
                })

            record["processing_seconds"] = round(
                perf_counter() - start,
                4
            )

            results.append(record)

            print(
                f"Page {page_number:02d} | "
                f"{record.get('extraction_method', 'failed')} | "
                f"Chars: {record['characters']} | "
                f"Words: {record['words']} | "
                f"{record['processing_seconds']}s",
                flush=True
            )

    successful = [
        item for item in results
        if item["status"] == "extracted"
    ]

    failed = [
        item["page"] for item in results
        if item["status"] == "failed"
    ]

    report = {
        "filename": path.name,
        "total_pages": len(results),
        "successful_pages": len(successful),
        "failed_pages": failed,
        "pages": results
    }

    (document_dir / "report.json").write_text(
        json.dumps(report, indent=2),
        encoding="utf-8"
    )

    print("\nSuccessful pages:", len(successful))
    print("Failed pages:", failed)

    return report


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    paths = sorted(
        RAW_DIR.glob("*.pdf")
    )

    if not paths:
        raise FileNotFoundError(
            "No PDF documents found"
        )

    reports = [
        process_document(path)
        for path in paths
    ]

    all_pages = [
        page
        for report in reports
        for page in report["pages"]
    ]

    summary = {
        "total_documents": len(reports),

        "total_pages": len(all_pages),

        "native_pages": sum(
            page.get("extraction_method") == "native"
            for page in all_pages
        ),

        "integrated_ocr_pages": sum(
            page.get("extraction_method")
            == "pymupdf_tesseract"
            for page in all_pages
        ),

        "fallback_ocr_pages": sum(
            page.get("extraction_method")
            == "background_removal_tesseract"
            for page in all_pages
        ),

        "successful_pages": sum(
            page["status"] == "extracted"
            for page in all_pages
        ),

        "failed_pages": sum(
            page["status"] == "failed"
            for page in all_pages
        ),

        "documents": reports
    }

    (OUTPUT_DIR / "summary.json").write_text(
        json.dumps(summary, indent=2),
        encoding="utf-8"
    )

    print("\n" + "=" * 65)
    print("FINAL DATASET SUMMARY")
    print("=" * 65)

    for key, value in summary.items():

        if key != "documents":
            print(f"{key}: {value}")

    if summary["failed_pages"]:
        print(
            "\nSome pages require further processing."
        )
        raise SystemExit(1)

    print(
        "\nExtraction completed. "
        "OCR quality review is still required."
    )


if __name__ == "__main__":
    main()
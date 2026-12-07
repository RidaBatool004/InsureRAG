import json
import logging

from pathlib import Path
from time import perf_counter

import pdfplumber


logging.getLogger(
    "pdfminer.pdffont"
).setLevel(logging.ERROR)


RAW_DIR = Path("datasets/raw")

OUTPUT_PATH = Path(
    "datasets/processed/table_extraction.json"
)


TEST_CASES = [
    ("Domestic-Air-Travel-Policy-Wording.pdf", 4),
    ("Policy-Wording-ScheduleEx.-Countries.pdf", 3)
]


results = []


for filename, page_number in TEST_CASES:

    path = RAW_DIR / filename

    print("\n" + "=" * 60)
    print("Document:", filename)
    print("Page:", page_number)

    with pdfplumber.open(path) as document:

        page = document.pages[page_number - 1]

        start = perf_counter()

        tables = page.extract_tables()

        strategy = "default"

        if not tables:

            tables = page.extract_tables({
                "vertical_strategy": "text",
                "horizontal_strategy": "text"
            })

            strategy = "text_alignment"

        elapsed = perf_counter() - start

        print("Strategy:", strategy)
        print("Tables found:", len(tables))

        for index, table in enumerate(tables, start=1):

            print("\nTable:", index)

            for row in table:

                print(row)

        results.append({
            "filename": filename,
            "page": page_number,
            "strategy": strategy,
            "table_count": len(tables),
            "processing_seconds": elapsed,
            "tables": tables
        })


OUTPUT_PATH.parent.mkdir(
    parents=True,
    exist_ok=True
)

OUTPUT_PATH.write_text(
    json.dumps(
        results,
        indent=2,
        ensure_ascii=False
    ),
    encoding="utf-8"
)

print("\nResults saved:", OUTPUT_PATH)
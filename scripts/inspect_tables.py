import json
import logging

from pathlib import Path

import pdfplumber


logging.getLogger(
    "pdfminer.pdffont"
).setLevel(logging.ERROR)


RAW_DIR = Path("datasets/raw")

OUTPUT_DIR = Path(
    "datasets/processed/table_inventory"
)


def inspect_document(path):

    results = []

    with pdfplumber.open(path) as document:

        for number, page in enumerate(
            document.pages,
            start=1
        ):

            print(
                f"Inspecting {path.name}, "
                f"page {number}...",
                flush=True
            )

            try:

                tables = page.find_tables()

                for index, table in enumerate(
                    tables,
                    start=1
                ):

                    rows = table.extract()

                    column_count = max(
                        (len(row) for row in rows),
                        default=0
                    )

                    record = {
                        "filename": path.name,
                        "page": number,
                        "table_index": index,
                        "bbox": list(table.bbox),
                        "row_count": len(rows),
                        "column_count": column_count,
                        "rows": rows,
                        "manually_verified": False
                    }

                    results.append(record)

                    print(
                        f"  Candidate table: "
                        f"{len(rows)} rows, "
                        f"{column_count} columns"
                    )

            except Exception as error:

                print(
                    "Table detection failed:",
                    error
                )

    return results


def main():

    OUTPUT_DIR.mkdir(
        parents=True,
        exist_ok=True
    )

    inventory = []

    for path in sorted(
        RAW_DIR.glob("*.pdf")
    ):

        print("\n" + "=" * 60)
        print(path.name)

        inventory.extend(
            inspect_document(path)
        )

    output = (
        OUTPUT_DIR / "inventory.json"
    )

    output.write_text(
        json.dumps(
            inventory,
            indent=2,
            ensure_ascii=False
        ),
        encoding="utf-8"
    )

    print("\nTotal candidate tables:", len(inventory))
    print("Saved:", output)


if __name__ == "__main__":
    main()
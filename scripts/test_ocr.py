import argparse
import json
from pathlib import Path
from time import perf_counter

import cv2
import numpy as np
import pymupdf
import pytesseract

from pytesseract import Output


RAW_DIR = Path("datasets/raw")

OUTPUT_DIR = Path(
    "datasets/processed/ocr_test"
)


def main():

    parser = argparse.ArgumentParser()

    parser.add_argument("filename")

    parser.add_argument(
        "--page",
        type=int,
        default=1
    )

    parser.add_argument(
        "--dpi",
        type=int,
        default=300
    )

    args = parser.parse_args()

    cv2.setNumThreads(2)

    pdf_path = RAW_DIR / args.filename

    if not pdf_path.exists():
        raise FileNotFoundError(pdf_path)

    output_dir = (
        OUTPUT_DIR
        / pdf_path.stem
        / f"page_{args.page}"
    )

    output_dir.mkdir(
        parents=True,
        exist_ok=True
    )

    with pymupdf.open(pdf_path) as document:

        if not 1 <= args.page <= len(document):
            raise ValueError("Invalid page number")

        page = document[args.page - 1]

        native_text = page.get_text().strip()

        print("Document:", pdf_path.name)
        print("Page:", args.page)
        print("Native characters:", len(native_text))

        pixmap = page.get_pixmap(
            dpi=args.dpi,
            colorspace=pymupdf.csRGB,
            alpha=False
        )

        image = np.frombuffer(
            pixmap.samples,
            dtype=np.uint8
        ).reshape(
            pixmap.height,
            pixmap.width,
            3
        )

        pixmap.save(
            str(output_dir / "original.png")
        )

        gray = cv2.cvtColor(
            image,
            cv2.COLOR_RGB2GRAY
        )

        enhanced = cv2.normalize(
            gray,
            None,
            0,
            255,
            cv2.NORM_MINMAX
        )

        cv2.imwrite(
            str(output_dir / "processed.png"),
            enhanced
        )

        config = (
            f"--oem 3 --psm 3 --dpi {args.dpi}"
        )

        print("\nRunning OCR...", flush=True)

        start = perf_counter()

        text = pytesseract.image_to_string(
            enhanced,
            lang="eng",
            config=config,
            timeout=120
        ).strip()

        data = pytesseract.image_to_data(
            enhanced,
            lang="eng",
            config=config,
            output_type=Output.DICT,
            timeout=120
        )

        elapsed = perf_counter() - start

        confidence_scores = [
            float(conf)
            for conf, word in zip(
                data["conf"],
                data["text"]
            )
            if float(conf) >= 0 and word.strip()
        ]

        mean_confidence = (
            sum(confidence_scores)
            / len(confidence_scores)
            if confidence_scores else 0
        )

        (output_dir / "extracted.txt").write_text(
            text,
            encoding="utf-8"
        )

        report = {
            "filename": pdf_path.name,
            "page": args.page,
            "dpi": args.dpi,
            "native_characters": len(native_text),
            "ocr_characters": len(text),
            "ocr_words": len(text.split()),
            "mean_word_confidence": mean_confidence,
            "processing_seconds": elapsed
        }

        (output_dir / "report.json").write_text(
            json.dumps(report, indent=2),
            encoding="utf-8"
        )

        print("\nOCR characters:", len(text))
        print("OCR words:", len(text.split()))

        print(
            "Mean OCR confidence:",
            round(mean_confidence, 2)
        )

        print(
            "Processing time:",
            round(elapsed, 3),
            "seconds"
        )

        print("\nExtracted text preview:\n")

        print(text[:2500])

        print("\nOutput directory:", output_dir)

        if not text:
            raise RuntimeError(
                "OCR returned empty text"
            )


if __name__ == "__main__":
    main()
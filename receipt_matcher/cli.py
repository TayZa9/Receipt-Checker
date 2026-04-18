from __future__ import annotations

import argparse
import sys

from .service import run_matching


def main() -> None:
    args = parse_args()
    summary = run_matching(
        receipts_dir=args.receipts_dir,
        orders_csv=args.orders_csv,
        output_csv=args.output_csv,
        tolerance=args.tolerance,
        max_combo_size=args.max_combo_size,
        move_files=args.move_files,
        matched_dir=args.matched_dir,
        unmatched_dir=args.unmatched_dir,
        tesseract_cmd=args.tesseract_cmd,
        progress_callback=cli_progress,
    )

    print(
        "Finished: "
        f"{summary.matched_count} MATCH, {summary.partial_count} PARTIAL, "
        f"{summary.no_match_count} NO_MATCH | "
        f"parsed receipts: {summary.parsed_receipts}, "
        f"unparsed receipts: {summary.unparsed_receipts}"
    )


def parse_args() -> argparse.Namespace:
    parser = argparse.ArgumentParser(
        description="Match receipt images to Binance P2P orders using OCR and bounded combination search."
    )
    parser.add_argument("--receipts-dir", required=True, help="Folder containing JPG/PNG receipt images.")
    parser.add_argument("--orders-csv", required=True, help="Binance CSV with order_id, amount, datetime.")
    parser.add_argument("--output-csv", required=True, help="Path for the generated match CSV.")
    parser.add_argument("--tolerance", type=int, default=1000, help="Allowed amount delta in MMK.")
    parser.add_argument(
        "--max-combo-size",
        type=int,
        default=4,
        choices=[1, 2, 3, 4],
        help="Maximum number of receipts allowed per order.",
    )
    parser.add_argument(
        "--move-files",
        action="store_true",
        help="Move matched and unmatched receipt images after processing.",
    )
    parser.add_argument(
        "--matched-dir",
        default=None,
        help="Destination directory for matched images. Defaults to <receipts-dir>/matched.",
    )
    parser.add_argument(
        "--unmatched-dir",
        default=None,
        help="Destination directory for unmatched images. Defaults to <receipts-dir>/unmatched.",
    )
    parser.add_argument(
        "--tesseract-cmd",
        default=None,
        help="Optional full path to the Tesseract OCR binary.",
    )
    return parser.parse_args()


def cli_progress(message: str, progress: float) -> None:
    if message.startswith("Processing receipt"):
        print(message)
    elif progress in {0.02, 0.78, 0.92, 0.96, 1.0}:
        print(message)


if __name__ == "__main__":
    try:
        main()
    except KeyboardInterrupt:
        print("Interrupted by user.", file=sys.stderr)
        raise SystemExit(130)

from __future__ import annotations

import os
from concurrent.futures import ProcessPoolExecutor, as_completed
from pathlib import Path
from typing import Callable, Optional

from .io import (
    build_receipts_dataframe,
    build_results_dataframe,
    list_receipt_images,
    load_orders_csv,
    move_receipts,
    validate_runtime_inputs,
    write_output_csv,
)
from .matcher import group_receipts_by_date, match_orders
from .models import MatchRunSummary, ReceiptRecord
from .ocr import ensure_tesseract_available, extract_text, set_tesseract_command
from .parser import extract_amount, extract_date


ProgressCallback = Callable[[str, float], None]


def run_matching(
    receipts_dir: str | Path,
    orders_csv: str | Path,
    output_csv: str | Path,
    tolerance: int = 1000,
    max_combo_size: int = 4,
    move_files: bool = False,
    matched_dir: str | Path | None = None,
    unmatched_dir: str | Path | None = None,
    tesseract_cmd: str | None = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> MatchRunSummary:
    receipts_dir_path = Path(receipts_dir)
    orders_csv_path = Path(orders_csv)
    output_csv_path = Path(output_csv)
    matched_dir_path = Path(matched_dir) if matched_dir is not None else receipts_dir_path / "matched"
    unmatched_dir_path = (
        Path(unmatched_dir) if unmatched_dir is not None else receipts_dir_path / "unmatched"
    )

    validate_runtime_inputs(
        receipts_dir=receipts_dir_path,
        orders_csv=orders_csv_path,
        output_csv=output_csv_path,
        max_combo_size=max_combo_size,
    )

    set_tesseract_command(tesseract_cmd)
    ensure_tesseract_available()
    emit_progress(progress_callback, "Loading input files", 0.02)

    image_paths = list_receipt_images(receipts_dir_path)
    orders = load_orders_csv(orders_csv_path)
    receipts = process_receipts(
        image_paths,
        tesseract_cmd=tesseract_cmd,
        progress_callback=progress_callback,
    )

    emit_progress(progress_callback, "Matching receipts to orders", 0.78)
    results = match_orders(
        orders=orders,
        receipts=receipts,
        tolerance=tolerance,
        max_combo_size=max_combo_size,
    )

    emit_progress(progress_callback, "Writing output CSV", 0.92)
    write_output_csv(results, output_csv_path)

    if move_files:
        emit_progress(progress_callback, "Moving matched and unmatched receipts", 0.96)
        move_receipts(
            receipts=receipts,
            matched_dir=matched_dir_path,
            unmatched_dir=unmatched_dir_path,
        )

    matched_count = sum(1 for result in results if result.status == "MATCH")
    partial_count = sum(1 for result in results if result.status == "PARTIAL")
    no_match_count = sum(1 for result in results if result.status == "NO_MATCH")
    parsed_receipts = sum(1 for receipt in receipts if receipt.amount is not None and receipt.receipt_date)
    failed_receipts = len(receipts) - parsed_receipts

    emit_progress(progress_callback, "Completed", 1.0)
    return MatchRunSummary(
        results=results,
        receipts=receipts,
        orders=orders,
        output_csv=output_csv_path,
        matched_count=matched_count,
        partial_count=partial_count,
        no_match_count=no_match_count,
        parsed_receipts=parsed_receipts,
        unparsed_receipts=failed_receipts,
    )


def process_receipts(
    image_paths: list[Path],
    tesseract_cmd: str | None = None,
    progress_callback: Optional[ProgressCallback] = None,
) -> list[ReceiptRecord]:
    total_images = len(image_paths)

    if total_images == 0:
        return []

    start_progress = 0.08
    end_progress = 0.75
    worker_count = min(total_images, max(1, os.cpu_count() or 1))

    if worker_count == 1:
        receipts = []
        for index, image_path in enumerate(image_paths, start=1):
            progress = start_progress + ((index - 1) / total_images) * (end_progress - start_progress)
            emit_progress(
                progress_callback,
                f"Processing receipt {index}/{total_images}: {image_path.name}",
                progress,
            )
            receipts.append(_process_single_receipt(image_path=image_path, tesseract_cmd=tesseract_cmd))

        emit_progress(progress_callback, "Finished OCR extraction", end_progress)
        return receipts

    emit_progress(
        progress_callback,
        f"Starting parallel OCR with {worker_count} workers",
        start_progress,
    )

    receipts_by_index: list[Optional[ReceiptRecord]] = [None] * total_images
    with ProcessPoolExecutor(max_workers=worker_count) as executor:
        future_to_index = {
            executor.submit(_process_single_receipt, image_path, tesseract_cmd): index
            for index, image_path in enumerate(image_paths)
        }

        completed = 0
        for future in as_completed(future_to_index):
            index = future_to_index[future]
            image_path = image_paths[index]
            receipts_by_index[index] = future.result()
            completed += 1

            progress = start_progress + (completed / total_images) * (end_progress - start_progress)
            emit_progress(
                progress_callback,
                f"Processed receipt {completed}/{total_images}: {image_path.name}",
                progress,
            )

    emit_progress(progress_callback, "Finished OCR extraction", end_progress)
    return [receipt for receipt in receipts_by_index if receipt is not None]


def _process_single_receipt(image_path: Path, tesseract_cmd: str | None = None) -> ReceiptRecord:
    set_tesseract_command(tesseract_cmd)

    receipt = ReceiptRecord(filename=image_path.name, path=image_path)
    try:
        receipt.raw_text = extract_text(image_path)
        receipt.amount = extract_amount(receipt.raw_text)
        receipt.receipt_dt = extract_date(receipt.raw_text)
        receipt.receipt_date = receipt.receipt_dt.strftime("%Y-%m-%d") if receipt.receipt_dt else None

        missing_parts = []
        if receipt.amount is None:
            missing_parts.append("amount")
        if receipt.receipt_date is None:
            missing_parts.append("date")
        if missing_parts:
            receipt.parse_error = f"Unable to parse {', '.join(missing_parts)}"
    except Exception as exc:
        receipt.parse_error = str(exc)

    return receipt


def emit_progress(callback: Optional[ProgressCallback], message: str, progress: float) -> None:
    if callback is not None:
        callback(message, max(0.0, min(1.0, progress)))

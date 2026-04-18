from __future__ import annotations

import json
import shutil
from pathlib import Path
from typing import Optional

try:
    import pandas as pd
except ImportError as exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "Missing dependency: pandas. Install it with `pip install pandas`."
    ) from exc

from .models import MatchResult, OrderRecord, ReceiptRecord
from .parser import normalize_csv_amount, parse_order_datetime


IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png"}


def validate_runtime_inputs(
    receipts_dir: Path,
    orders_csv: Path,
    output_csv: Path,
    max_combo_size: int,
) -> None:
    if not receipts_dir.exists() or not receipts_dir.is_dir():
        raise SystemExit(f"Receipts directory does not exist or is not a directory: {receipts_dir}")
    if not orders_csv.exists() or not orders_csv.is_file():
        raise SystemExit(f"Orders CSV does not exist: {orders_csv}")
    if max_combo_size not in {1, 2, 3, 4}:
        raise SystemExit("max_combo_size must be between 1 and 4.")
    output_csv.parent.mkdir(parents=True, exist_ok=True)


def list_receipt_images(receipts_dir: Path) -> list[Path]:
    return sorted(
        path
        for path in receipts_dir.iterdir()
        if path.is_file() and path.suffix.lower() in IMAGE_EXTENSIONS
    )


def load_orders_csv(csv_path: Path) -> list[OrderRecord]:
    dataframe = pd.read_csv(csv_path)
    dataframe.columns = [str(column).strip() for column in dataframe.columns]

    required_columns = {"order_id", "amount", "datetime"}
    missing_columns = sorted(required_columns - set(dataframe.columns))
    if missing_columns:
        raise SystemExit(f"Orders CSV is missing required columns: {', '.join(missing_columns)}")

    orders: list[OrderRecord] = []
    for row_index, row in dataframe.iterrows():
        order_id = str(row["order_id"]).strip()
        amount = normalize_csv_amount(row["amount"])
        order_dt = parse_order_datetime(row["datetime"])

        if not order_id:
            raise SystemExit(f"Row {row_index + 2}: order_id is empty.")
        if amount is None:
            raise SystemExit(f"Row {row_index + 2}: amount is invalid: {row['amount']!r}")
        if order_dt is None:
            raise SystemExit(f"Row {row_index + 2}: datetime is invalid: {row['datetime']!r}")

        orders.append(
            OrderRecord(
                order_id=order_id,
                amount=amount,
                order_dt=order_dt,
                order_date=order_dt.strftime("%Y-%m-%d"),
            )
        )
    return orders


def build_results_dataframe(results: list[MatchResult]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "order_id": result.order_id,
                "order_amount": result.order_amount,
                "matched_receipts": json.dumps(result.matched_receipts),
                "status": result.status,
            }
            for result in results
        ]
    )


def build_receipts_dataframe(receipts: list[ReceiptRecord]) -> pd.DataFrame:
    return pd.DataFrame(
        [
            {
                "filename": receipt.filename,
                "amount": receipt.amount,
                "receipt_datetime": (
                    receipt.receipt_dt.isoformat(sep=" ", timespec="seconds")
                    if receipt.receipt_dt
                    else None
                ),
                "receipt_date": receipt.receipt_date,
                "used": receipt.used,
                "parse_error": receipt.parse_error,
            }
            for receipt in receipts
        ]
    )


def write_output_csv(results: list[MatchResult], output_path: Path) -> None:
    output_path.parent.mkdir(parents=True, exist_ok=True)
    build_results_dataframe(results).to_csv(output_path, index=False)


def move_receipts(receipts: list[ReceiptRecord], matched_dir: Path, unmatched_dir: Path) -> None:
    matched_dir.mkdir(parents=True, exist_ok=True)
    unmatched_dir.mkdir(parents=True, exist_ok=True)

    for receipt in receipts:
        destination_dir = matched_dir if receipt.used else unmatched_dir
        safe_move(receipt.path, destination_dir / receipt.filename)


def safe_move(source: Path, destination: Path) -> None:
    if not source.exists():
        return

    candidate = destination
    counter = 1
    while candidate.exists():
        candidate = destination.with_name(f"{destination.stem}_{counter}{destination.suffix}")
        counter += 1
    shutil.move(str(source), str(candidate))

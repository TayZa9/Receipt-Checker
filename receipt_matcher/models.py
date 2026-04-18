from __future__ import annotations

from dataclasses import dataclass
from datetime import datetime
from pathlib import Path
from typing import Optional


@dataclass
class ReceiptRecord:
    filename: str
    path: Path
    raw_text: str = ""
    amount: Optional[int] = None
    receipt_dt: Optional[datetime] = None
    receipt_date: Optional[str] = None
    used: bool = False
    parse_error: Optional[str] = None


@dataclass
class OrderRecord:
    order_id: str
    amount: int
    order_dt: datetime
    order_date: str


@dataclass
class MatchResult:
    order_id: str
    order_amount: int
    matched_receipts: list[str]
    matched_total: int
    status: str


@dataclass
class CandidateMatch:
    receipts: list[ReceiptRecord]
    total: int
    status: str


@dataclass
class MatchRunSummary:
    results: list[MatchResult]
    receipts: list[ReceiptRecord]
    orders: list[OrderRecord]
    output_csv: Path
    matched_count: int
    partial_count: int
    no_match_count: int
    parsed_receipts: int
    unparsed_receipts: int

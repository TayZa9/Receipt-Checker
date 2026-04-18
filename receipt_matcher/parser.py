from __future__ import annotations

import math
import re
from datetime import datetime
from typing import Optional

try:
    import pandas as pd
except ImportError as exc:  # pragma: no cover - dependency guard
    raise SystemExit(
        "Missing dependency: pandas. Install it with `pip install pandas`."
    ) from exc


AMOUNT_KEYWORDS = {
    "amount",
    "transfer",
    "transferred",
    "payment",
    "paid",
    "send",
    "sent",
    "receive",
    "received",
    "deposit",
    "cash",
    "mmk",
    "ks",
    "kyat",
}
NEGATIVE_AMOUNT_KEYWORDS = {
    "balance",
    "available",
    "account",
    "phone",
    "mobile",
    "reference",
    "ref",
    "trace",
    "id",
}
DATE_PATTERNS = [
    re.compile(r"\b\d{4}[./-]\d{1,2}[./-]\d{1,2}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?\b"),
    re.compile(r"\b\d{1,2}[./-]\d{1,2}[./-]\d{2,4}(?:[ T]\d{1,2}:\d{2}(?::\d{2})?)?\b"),
    re.compile(
        r"\b\d{1,2}\s+[A-Za-z]{3,9}\s+\d{2,4}(?:\s+\d{1,2}:\d{2}(?::\d{2})?)?\b"
    ),
]
MONTH_NAME_FORMATS = [
    "%d %b %Y %H:%M:%S",
    "%d %b %Y %H:%M",
    "%d %B %Y %H:%M:%S",
    "%d %B %Y %H:%M",
    "%d %b %Y",
    "%d %B %Y",
    "%d %b %y %H:%M:%S",
    "%d %b %y %H:%M",
    "%d %B %y %H:%M:%S",
    "%d %B %y %H:%M",
    "%d %b %y",
    "%d %B %y",
]


def extract_amount(text: str) -> Optional[int]:
    if not text:
        return None

    lowered_text = re.sub(r"\s+", " ", text.lower())
    candidates: list[tuple[int, int, int]] = []

    for match in re.finditer(r"(?<!\d)(\d[\d,.\s]{2,}\d|\d{4,10})(?!\d)", lowered_text):
        raw_value = match.group(0)
        digits = re.sub(r"\D", "", raw_value)
        if not digits:
            continue

        amount = int(digits)
        if amount < 10_000 or amount > 100_000_000:
            continue

        window_start = max(0, match.start() - 35)
        window_end = min(len(lowered_text), match.end() + 35)
        window = lowered_text[window_start:window_end]

        score = 0
        if any(keyword in window for keyword in AMOUNT_KEYWORDS):
            score += 5
        if any(keyword in window for keyword in NEGATIVE_AMOUNT_KEYWORDS):
            score -= 3
        if raw_value.count(",") + raw_value.count(".") >= 1:
            score += 1
        if 50_000 <= amount <= 1_500_000:
            score += 2
        elif amount <= 5_000_000:
            score += 1
        if len(digits) >= 6:
            score += 1

        candidates.append((score, amount, -match.start()))

    if not candidates:
        return None

    candidates.sort(reverse=True)
    return candidates[0][1]


def extract_date(text: str) -> Optional[datetime]:
    if not text:
        return None

    normalized_text = re.sub(r"\s+", " ", text.strip())
    for pattern in DATE_PATTERNS:
        for match in pattern.finditer(normalized_text):
            raw_candidate = match.group(0).strip()
            parsed = parse_date_candidate(raw_candidate)
            if parsed is not None:
                return parsed
    return None


def parse_date_candidate(candidate: str) -> Optional[datetime]:
    candidate = re.sub(r"\s+", " ", candidate.strip())
    if re.search(r"[A-Za-z]", candidate):
        for fmt in MONTH_NAME_FORMATS:
            try:
                return datetime.strptime(candidate, fmt)
            except ValueError:
                continue
        return None

    normalized = candidate.replace(".", "/").replace("-", "/").replace("T", " ")
    year_first_formats = [
        "%Y/%m/%d %H:%M:%S",
        "%Y/%m/%d %H:%M",
        "%Y/%m/%d",
    ]
    day_first_formats = [
        "%d/%m/%Y %H:%M:%S",
        "%d/%m/%Y %H:%M",
        "%d/%m/%Y",
        "%d/%m/%y %H:%M:%S",
        "%d/%m/%y %H:%M",
        "%d/%m/%y",
    ]
    formats = year_first_formats if re.match(r"^\d{4}/", normalized) else day_first_formats
    for fmt in formats:
        try:
            return datetime.strptime(normalized, fmt)
        except ValueError:
            continue
    return None


def normalize_csv_amount(value: object) -> Optional[int]:
    if value is None or (isinstance(value, float) and math.isnan(value)):
        return None

    cleaned = re.sub(r"[^\d]", "", str(value))
    if not cleaned:
        return None
    return int(cleaned)


def parse_order_datetime(value: object) -> Optional[datetime]:
    text = str(value).strip()
    if not text:
        return None

    for dayfirst in (False, True):
        try:
            parsed = pd.to_datetime(text, errors="raise", dayfirst=dayfirst)
            return parsed.to_pydatetime()
        except Exception:
            continue
    return None

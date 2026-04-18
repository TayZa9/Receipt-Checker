from __future__ import annotations

from bisect import bisect_left, bisect_right
from collections import defaultdict
from datetime import datetime
from typing import Iterable, Optional

from .models import CandidateMatch, MatchResult, OrderRecord, ReceiptRecord


def group_receipts_by_date(receipts: Iterable[ReceiptRecord]) -> dict[str, list[ReceiptRecord]]:
    grouped: dict[str, list[ReceiptRecord]] = defaultdict(list)
    for receipt in receipts:
        if receipt.receipt_date and receipt.amount is not None:
            grouped[receipt.receipt_date].append(receipt)
    return grouped


def find_matching_combination(
    receipts: list[ReceiptRecord],
    target: int,
    tolerance: int = 1000,
    max_combo_size: int = 4,
    order_dt: Optional[datetime] = None,
    exact_only: bool = False,
) -> Optional[CandidateMatch]:
    candidates = [
        receipt
        for receipt in receipts
        if not receipt.used and receipt.amount is not None and receipt.amount <= target + tolerance
    ]
    if not candidates:
        return None

    best_exact: Optional[CandidateMatch] = None
    best_partial: Optional[CandidateMatch] = None
    amounts = [receipt.amount or 0 for receipt in candidates]

    def consider(indexes: tuple[int, ...], total: int) -> None:
        nonlocal best_exact, best_partial

        unique_indexes = tuple(sorted(set(indexes)))
        if len(unique_indexes) != len(indexes) or len(unique_indexes) > max_combo_size:
            return

        matched_receipts = [candidates[idx] for idx in unique_indexes]
        if abs(total - target) <= tolerance:
            candidate = CandidateMatch(receipts=matched_receipts, total=total, status="MATCH")
            if _is_better_exact(candidate, best_exact, target, order_dt):
                best_exact = candidate
        elif not exact_only and total < target - tolerance:
            candidate = CandidateMatch(receipts=matched_receipts, total=total, status="PARTIAL")
            if _is_better_partial(candidate, best_partial, target, order_dt):
                best_partial = candidate

    if max_combo_size >= 1:
        for index, amount in enumerate(amounts):
            consider((index,), amount)

    if max_combo_size >= 2 and len(candidates) >= 2:
        _consider_pairs(amounts, consider, target, tolerance, exact_only)

    if max_combo_size >= 3 and len(candidates) >= 3:
        pair_entries, pair_totals = _build_pair_sums(amounts)
        _consider_triples(
            amounts=amounts,
            pair_entries=pair_entries,
            pair_totals=pair_totals,
            consider=consider,
            target=target,
            tolerance=tolerance,
            exact_only=exact_only,
        )
        if max_combo_size >= 4 and len(candidates) >= 4:
            _consider_quads(
                pair_entries=pair_entries,
                pair_totals=pair_totals,
                consider=consider,
                target=target,
                tolerance=tolerance,
                exact_only=exact_only,
            )

    return best_exact or best_partial


def match_orders(
    orders: list[OrderRecord],
    receipts: list[ReceiptRecord],
    tolerance: int,
    max_combo_size: int,
) -> list[MatchResult]:
    receipt_groups = group_receipts_by_date(receipts)
    order_groups: dict[str, list[tuple[int, OrderRecord]]] = defaultdict(list)
    for index, order in enumerate(orders):
        order_groups[order.order_date].append((index, order))

    results: list[Optional[MatchResult]] = [None] * len(orders)

    for order_date, grouped_orders in order_groups.items():
        grouped_orders.sort(key=lambda item: item[1].order_dt)
        bucket_receipts = receipt_groups.get(order_date, [])

        for original_index, order in grouped_orders:
            candidate = find_matching_combination(
                receipts=bucket_receipts,
                target=order.amount,
                tolerance=tolerance,
                max_combo_size=max_combo_size,
                order_dt=order.order_dt,
                exact_only=True,
            )
            if candidate:
                mark_receipts_used(candidate.receipts)
                results[original_index] = MatchResult(
                    order_id=order.order_id,
                    order_amount=order.amount,
                    matched_receipts=[receipt.filename for receipt in candidate.receipts],
                    matched_total=candidate.total,
                    status=candidate.status,
                )

        for original_index, order in grouped_orders:
            if results[original_index] is not None:
                continue

            candidate = find_matching_combination(
                receipts=bucket_receipts,
                target=order.amount,
                tolerance=tolerance,
                max_combo_size=max_combo_size,
                order_dt=order.order_dt,
                exact_only=False,
            )
            if candidate:
                mark_receipts_used(candidate.receipts)
                results[original_index] = MatchResult(
                    order_id=order.order_id,
                    order_amount=order.amount,
                    matched_receipts=[receipt.filename for receipt in candidate.receipts],
                    matched_total=candidate.total,
                    status=candidate.status,
                )
            else:
                results[original_index] = MatchResult(
                    order_id=order.order_id,
                    order_amount=order.amount,
                    matched_receipts=[],
                    matched_total=0,
                    status="NO_MATCH",
                )

    return [result for result in results if result is not None]


def mark_receipts_used(receipts: Iterable[ReceiptRecord]) -> None:
    for receipt in receipts:
        receipt.used = True


def _build_pair_sums(amounts: list[int]) -> tuple[list[tuple[int, int, int]], list[int]]:
    pair_entries: list[tuple[int, int, int]] = []
    for first_index in range(len(amounts) - 1):
        first_amount = amounts[first_index]
        for second_index in range(first_index + 1, len(amounts)):
            pair_entries.append((first_amount + amounts[second_index], first_index, second_index))

    pair_entries.sort(key=lambda item: item[0])
    pair_totals = [entry[0] for entry in pair_entries]
    return pair_entries, pair_totals


def _consider_pairs(
    amounts: list[int],
    consider,
    target: int,
    tolerance: int,
    exact_only: bool,
) -> None:
    indexed_amounts = sorted((amount, index) for index, amount in enumerate(amounts))
    left = 0
    right = len(indexed_amounts) - 1

    while left < right:
        left_amount, left_index = indexed_amounts[left]
        right_amount, right_index = indexed_amounts[right]
        total = left_amount + right_amount
        if total < target - tolerance:
            if not exact_only:
                consider((left_index, right_index), total)
            left += 1
        elif total > target + tolerance:
            right -= 1
        else:
            matching_left = left
            matching_right = right
            while matching_left <= matching_right and indexed_amounts[matching_left][0] == left_amount:
                current_right = matching_right
                while current_right >= matching_left and indexed_amounts[current_right][0] == right_amount:
                    if indexed_amounts[matching_left][1] != indexed_amounts[current_right][1]:
                        consider(
                            (
                                indexed_amounts[matching_left][1],
                                indexed_amounts[current_right][1],
                            ),
                            total,
                        )
                    current_right -= 1
                matching_left += 1
            left += 1
            right -= 1

    if exact_only:
        return

    best_partial_total = -1
    best_pair: Optional[tuple[int, int]] = None
    left = 0
    right = len(indexed_amounts) - 1
    partial_limit = target - tolerance - 1

    while left < right:
        left_amount, left_index = indexed_amounts[left]
        right_amount, right_index = indexed_amounts[right]
        total = left_amount + right_amount
        if total <= partial_limit:
            if total > best_partial_total:
                best_partial_total = total
                best_pair = (left_index, right_index)
            left += 1
        else:
            right -= 1

    if best_pair is not None:
        consider(best_pair, best_partial_total)


def _consider_triples(
    amounts: list[int],
    pair_entries: list[tuple[int, int, int]],
    pair_totals: list[int],
    consider,
    target: int,
    tolerance: int,
    exact_only: bool,
) -> None:
    seen_exact: set[tuple[int, int, int]] = set()
    for third_index, amount in enumerate(amounts):
        low = target - tolerance - amount
        high = target + tolerance - amount
        start = bisect_left(pair_totals, low)
        end = bisect_right(pair_totals, high)
        for pair_total, first_index, second_index in pair_entries[start:end]:
            if third_index in (first_index, second_index):
                continue
            key = tuple(sorted((first_index, second_index, third_index)))
            if key in seen_exact:
                continue
            seen_exact.add(key)
            consider(key, pair_total + amount)

    if exact_only:
        return

    seen_partial: set[tuple[int, int, int]] = set()
    for third_index, amount in enumerate(amounts):
        limit = target - tolerance - 1 - amount
        position = bisect_right(pair_totals, limit) - 1
        while position >= 0:
            pair_total, first_index, second_index = pair_entries[position]
            if third_index not in (first_index, second_index):
                key = tuple(sorted((first_index, second_index, third_index)))
                if key not in seen_partial:
                    seen_partial.add(key)
                    consider(key, pair_total + amount)
                break
            position -= 1


def _consider_quads(
    pair_entries: list[tuple[int, int, int]],
    pair_totals: list[int],
    consider,
    target: int,
    tolerance: int,
    exact_only: bool,
) -> None:
    seen_exact: set[tuple[int, int, int, int]] = set()
    for left_total, first_index, second_index in pair_entries:
        low = target - tolerance - left_total
        high = target + tolerance - left_total
        start = bisect_left(pair_totals, low)
        end = bisect_right(pair_totals, high)
        for right_total, third_index, fourth_index in pair_entries[start:end]:
            indexes = (first_index, second_index, third_index, fourth_index)
            if len(set(indexes)) != 4:
                continue
            key = tuple(sorted(indexes))
            if key in seen_exact:
                continue
            seen_exact.add(key)
            consider(key, left_total + right_total)

    if exact_only:
        return

    seen_partial: set[tuple[int, int, int, int]] = set()
    for left_total, first_index, second_index in pair_entries:
        limit = target - tolerance - 1 - left_total
        position = bisect_right(pair_totals, limit) - 1
        while position >= 0:
            right_total, third_index, fourth_index = pair_entries[position]
            indexes = (first_index, second_index, third_index, fourth_index)
            if len(set(indexes)) == 4:
                key = tuple(sorted(indexes))
                if key not in seen_partial:
                    seen_partial.add(key)
                    consider(key, left_total + right_total)
                break
            position -= 1


def _is_better_exact(
    candidate: CandidateMatch,
    current: Optional[CandidateMatch],
    target: int,
    order_dt: Optional[datetime],
) -> bool:
    if current is None:
        return True
    return _exact_rank(candidate, target, order_dt) < _exact_rank(current, target, order_dt)


def _is_better_partial(
    candidate: CandidateMatch,
    current: Optional[CandidateMatch],
    target: int,
    order_dt: Optional[datetime],
) -> bool:
    if current is None:
        return True
    return _partial_rank(candidate, target, order_dt) < _partial_rank(current, target, order_dt)


def _exact_rank(candidate: CandidateMatch, target: int, order_dt: Optional[datetime]) -> tuple[int, int, float]:
    return (
        abs(candidate.total - target),
        len(candidate.receipts),
        _time_gap_seconds(candidate.receipts, order_dt),
    )


def _partial_rank(candidate: CandidateMatch, target: int, order_dt: Optional[datetime]) -> tuple[int, int, float]:
    return (
        target - candidate.total,
        len(candidate.receipts),
        _time_gap_seconds(candidate.receipts, order_dt),
    )


def _time_gap_seconds(receipts: list[ReceiptRecord], order_dt: Optional[datetime]) -> float:
    if order_dt is None:
        return 0.0
    if any(receipt.receipt_dt is None for receipt in receipts):
        return float("inf")
    return sum(abs((receipt.receipt_dt - order_dt).total_seconds()) for receipt in receipts if receipt.receipt_dt)

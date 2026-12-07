"""Order statistics via randomized and deterministic selection. Owner: Yony.

Definitions (shared with ``baselines.py`` so results can be compared exactly):
* ``select(xs, k)`` returns the k-th smallest, **1-indexed** (1 <= k <= n).
* median of n values: the middle value if n is odd, otherwise the mean of the
  (n/2)-th and (n/2 + 1)-th smallest.
* percentile(p) uses nearest rank: the ceil(p/100 * n)-th smallest (min rank 1).
* top_k: the k largest values, descending.
Do not sort the whole list in this module; that is the baseline being beaten.
"""

from __future__ import annotations

import math
import random


def rselect(xs: list[int], k: int, rng: random.Random | None = None) -> int:
    """Randomized selection, expected O(n)."""
    n = len(xs)
    if not 1 <= k <= n:
        raise ValueError(f"k={k} out of range for n={n}")

    values = list(xs)
    picker = rng if rng is not None else random

    while len(values) > 1:
        pivot = picker.choice(values)
        lows = [value for value in values if value < pivot]
        pivots = [value for value in values if value == pivot]
        highs = [value for value in values if value > pivot]

        if k <= len(lows):
            values = lows
        elif k <= len(lows) + len(pivots):
            return pivot
        else:
            k -= len(lows) + len(pivots)
            values = highs

    return values[0]


def dselect(xs: list[int], k: int) -> int:
    """Deterministic median-of-medians selection, worst-case O(n)."""
    n = len(xs)
    if not 1 <= k <= n:
        raise ValueError(f"k={k} out of range for n={n}")

    values = list(xs)

    def median_of_medians(items: list[int]) -> int:
        if len(items) <= 5:
            return sorted(items)[len(items) // 2]

        groups = [items[i:i + 5] for i in range(0, len(items), 5)]
        medians = [sorted(group)[len(group) // 2] for group in groups]
        return median_of_medians(medians)

    while len(values) > 1:
        pivot = median_of_medians(values)
        lows = [value for value in values if value < pivot]
        pivots = [value for value in values if value == pivot]
        highs = [value for value in values if value > pivot]

        if k <= len(lows):
            values = lows
        elif k <= len(lows) + len(pivots):
            return pivot
        else:
            k -= len(lows) + len(pivots)
            values = highs

    return values[0]


def median(xs: list[int], method: str = "dselect") -> float:
    n = len(xs)
    if n == 0:
        raise ValueError("median of empty list")

    if method == "rselect":
        select = rselect
        rng = random.Random()
    elif method == "dselect":
        select = dselect
    else:
        raise ValueError(f"unknown selection method: {method}")

    if n % 2:
        if method == "rselect":
            return float(select(xs, n // 2 + 1, rng))
        return float(select(xs, n // 2 + 1))

    if method == "rselect":
        lower = select(xs, n // 2, rng)
        upper = select(xs, n // 2 + 1, rng)
    else:
        lower = select(xs, n // 2)
        upper = select(xs, n // 2 + 1)
    return (lower + upper) / 2


def percentile(xs: list[int], p: float, method: str = "dselect") -> int:
    n = len(xs)
    if n == 0:
        raise ValueError("percentile of empty list")

    rank = max(1, math.ceil(p / 100 * n))

    if method == "rselect":
        return rselect(xs, rank)
    if method == "dselect":
        return dselect(xs, rank)
    raise ValueError(f"unknown selection method: {method}")


def top_k(xs: list[int], k: int, method: str = "dselect") -> list[int]:
    """Find the threshold with selection, then collect and sort only the k results."""
    n = len(xs)
    if n == 0:
        return []
    if k <= 0:
        return []
    if k > n:
        k = n

    if method == "rselect":
        threshold = rselect(xs, n - k + 1)
    elif method == "dselect":
        threshold = dselect(xs, n - k + 1)
    else:
        raise ValueError(f"unknown selection method: {method}")

    selected = [value for value in xs if value >= threshold]
    if len(selected) > k:
        selected = sorted(selected, reverse=True)[:k]
    else:
        selected.sort(reverse=True)
    return selected

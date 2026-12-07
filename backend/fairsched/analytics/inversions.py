"""Ranking disagreement via inversion counting. Owner: Yony.

An inversion is a pair i < j with xs[i] > xs[j]. To compare a policy against a
reference ranking, map each patient to its reference rank and list those ranks
in service order; the inversion count of that list is the disagreement.
"""

from __future__ import annotations


def count_inversions(xs: list[int]) -> int:
    """Return the number of inversions in ``xs`` in O(n log n) time.

    A merge-sort pass counts an inversion for every pair ``(i, j)`` whose
    left element is greater than its right element.  When the left element
    ``left[i]`` is greater than ``right[j]``, every remaining element in the
    left half is also greater than ``right[j]``, so ``len(left) - i`` pairs
    can be counted at once.

    The input is copied rather than sorted in place, preserving the caller's
    list.  Equal elements are not inversions.
    """
    if len(xs) < 2:
        return 0

    values = list(xs)
    scratch = [0] * len(values)

    def merge_sort(left: int, right: int) -> int:
        if right - left <= 1:
            return 0

        middle = left + (right - left) // 2
        count = merge_sort(left, middle)
        count += merge_sort(middle, right)

        i = left
        j = middle
        k = left

        while i < middle and j < right:
            if values[i] <= values[j]:
                scratch[k] = values[i]
                i += 1
            else:
                scratch[k] = values[j]
                j += 1
                count += middle - i
            k += 1

        while i < middle:
            scratch[k] = values[i]
            i += 1
            k += 1

        while j < right:
            scratch[k] = values[j]
            j += 1
            k += 1

        values[left:right] = scratch[left:right]
        return count

    return merge_sort(0, len(values))


def normalized(inversions: int, n: int) -> float:
    """inversions / (n choose 2), or 0.0 when n < 2."""
    return 0.0 if n < 2 else inversions / (n * (n - 1) / 2)

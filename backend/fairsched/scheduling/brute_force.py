"""Brute-force optimal solver for small instances. Owner: Noam.

Search over every permutation of patients as a service order. For a given
order, each next patient goes to the earliest-free provider (still alive per
its shift) and starts at ``max(provider_free, arrival_time)``; if that start is
at or past the provider's shift_end the patient is unserved. Minimize
``(number unserved, sum(weight(p, start) * wait))`` lexicographically, ties
broken by the lexicographically smallest order of patient ids. Appointment
``order`` is the rank by ``(start, provider_id)``, as everywhere else.
"""

from __future__ import annotations

from itertools import permutations

from fairsched.datastructures import MinHeap
from fairsched.scheduling.policies import weight
from fairsched.schema import Appointment, Dataset, Patient, PolicyName, Provider, Schedule, WeightConfig

MAX_BRUTE_FORCE_PATIENTS = 8

# (patient_id, provider_id, start, end, wait)
_Booking = tuple[str, str, int, int, int]


def _dispatch(
    order: tuple[Patient, ...], providers: list[Provider], weights: WeightConfig
) -> tuple[tuple[int, float], list[_Booking]]:
    """Serve patients in ``order``, each on the earliest-free provider. Returns ((unserved, cost), bookings)."""
    shift_end = {pr.id: pr.shift_end for pr in providers}
    heap = MinHeap([(pr.shift_start, pr.id) for pr in providers])
    bookings: list[_Booking] = []
    unserved = 0
    cost = 0.0

    for p in order:
        # Drop providers whose shift is already over
        while len(heap) and heap.peek()[0] >= shift_end[heap.peek()[1]]:
            heap.pop()
        if not len(heap):
            unserved += 1
            continue

        free, pid = heap.pop()
        start = max(free, p.arrival_time)
        if start >= shift_end[pid]:
            unserved += 1
            heap.push((free, pid))
            continue

        wait = start - p.arrival_time
        cost += weight(p, start, weights) * wait
        bookings.append((p.id, pid, start, start + p.visit_length, wait))
        heap.push((start + p.visit_length, pid))

    return (unserved, cost), bookings


def solve_optimal(dataset: Dataset, weights: WeightConfig) -> Schedule:
    """Raises ValueError if the dataset has more than MAX_BRUTE_FORCE_PATIENTS patients."""
    if len(dataset.patients) > MAX_BRUTE_FORCE_PATIENTS:
        raise ValueError(f"Dataset has more than {MAX_BRUTE_FORCE_PATIENTS} patients")

    best_cost: tuple[int, float] | None = None
    best_bookings: list[_Booking] = []
    for order in permutations(sorted(dataset.patients, key=lambda p: p.id)):
        cost, bookings = _dispatch(order, dataset.providers, weights)
        if best_cost is None or cost < best_cost:  # strict: earlier (lexicographically smaller) order wins ties
            best_cost, best_bookings = cost, bookings

    best_bookings.sort(key=lambda b: (b[2], b[1]))
    appointments = [
        Appointment(patient_id=pid, provider_id=prov, start=start, end=end, wait=wait, order=i)
        for i, (pid, prov, start, end, wait) in enumerate(best_bookings)
    ]
    served = {a.patient_id for a in appointments}
    unserved = [p.id for p in sorted(dataset.patients, key=lambda p: (p.arrival_time, p.id)) if p.id not in served]
    return Schedule(policy=PolicyName.OPTIMAL, appointments=appointments, unserved=unserved)

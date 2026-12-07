"""Online simulation loop. Owner: Noam.

Semantics (the reference implementation in ``fairsched.reference`` follows
these exactly, so results must match it):

1. Put every provider in a MinHeap keyed ``(max(shift_start, 0), provider_id)``.
2. Pop the earliest-free provider at time ``t``. If ``t >= shift_end`` the
   provider is done for the day (do not push it back).
3. Waiting = patients with ``arrival_time <= t`` not yet served.
   * If empty and patients remain: push the provider back at the next arrival time.
   * If empty and none remain: stop.
4. Otherwise serve the waiting patient with the smallest ``policy key(p, t)``:
   ``start = t``, ``end = t + visit_length``; push the provider back at ``end``.
5. Patients never served are ``unserved`` (listed in arrival order).
"""

from __future__ import annotations

from fairsched.datastructures import HashTable, MinHeap
from fairsched.scheduling.policies import make_key
from fairsched.schema import Appointment, Dataset, Patient, PolicyName, Schedule, WeightConfig


def simulate(dataset: Dataset, policy: PolicyName, weights: WeightConfig) -> Schedule:
    """Run one online policy (fifo, sjf, urgency, wspt) over the dataset.

    Use MinHeap for provider dispatch and HashTable for patient lookup.
    """
    key = make_key(policy, weights)
    # A patient's key only changes while waiting under WSPT with aging; otherwise a heap can hold the waiting room
    static_keys = policy != PolicyName.WSPT or weights.aging_rate == 0

    patients = sorted(dataset.patients, key=lambda p: (p.arrival_time, p.id))
    by_id: HashTable[str, Patient] = HashTable()
    for p in patients:
        by_id.put(p.id, p)
    shift_end: HashTable[str, int] = HashTable()
    for pr in dataset.providers:
        shift_end.put(pr.id, pr.shift_end)

    providers = MinHeap([(pr.shift_start, pr.id) for pr in dataset.providers])
    waiting_heap: MinHeap[tuple[tuple, str]] = MinHeap()
    waiting: HashTable[str, Patient] = HashTable()
    next_arrival = 0
    appointments: list[Appointment] = []
    served: HashTable[str, bool] = HashTable()

    while len(providers):
        t, pid = providers.pop()
        if t >= shift_end.get(pid):
            continue

        while next_arrival < len(patients) and patients[next_arrival].arrival_time <= t:
            p = patients[next_arrival]
            next_arrival += 1
            if static_keys:
                waiting_heap.push((key(p, t), p.id))
            else:
                waiting.put(p.id, p)

        if not (len(waiting_heap) if static_keys else len(waiting)):
            if next_arrival < len(patients):
                providers.push((patients[next_arrival].arrival_time, pid))
                continue
            break

        if static_keys:
            _, best_id = waiting_heap.pop()
        else:
            best_id = min(waiting.keys(), key=lambda i: key(by_id.get(i), t))
            waiting.remove(best_id)

        p = by_id.get(best_id)
        end = t + p.visit_length
        # Providers pop in (t, provider_id) order, so appointments are already ranked by (start, provider_id)
        appointments.append(
            Appointment(
                patient_id=p.id, provider_id=pid, start=t, end=end, wait=t - p.arrival_time, order=len(appointments)
            )
        )
        served.put(p.id, True)
        providers.push((end, pid))

    unserved = [p.id for p in patients if p.id not in served]
    return Schedule(policy=policy, appointments=appointments, unserved=unserved)

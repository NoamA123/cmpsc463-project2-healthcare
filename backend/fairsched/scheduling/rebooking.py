"""Cancellations and rebooking on top of a finished schedule. Owner: Noam.

Each provider's free time becomes Slots in a SlotTree. Cancelling an
appointment frees its slot; rebooking places a patient in the earliest slot
that starts at or after ``not_before`` and is long enough for the visit.

Rules:
* Free slots lie inside the provider's shift. A cancelled visit that ran past
  ``shift_end`` only frees the part before ``shift_end``.
* Adjacent free slots are merged, so a cancellation next to existing free time
  creates one longer slot.
* A rebooked visit must fit entirely inside one free slot (no overtime), cannot
  start before the patient's arrival, and may start partway into a slot.
* Across providers the earliest start wins, ties broken by provider_id.
"""

from __future__ import annotations

from fairsched.datastructures import HashTable, Slot, SlotTree
from fairsched.schema import Appointment, Dataset, Patient, Schedule


class SlotManager:
    def __init__(self, dataset: Dataset, schedule: Schedule) -> None:
        """Build one SlotTree per provider from the gaps in ``schedule``."""
        self._dataset = dataset
        self._policy = schedule.policy
        self._patients: HashTable[str, Patient] = HashTable()
        for p in dataset.patients:
            self._patients.put(p.id, p)
        self._shift_end: HashTable[str, int] = HashTable()
        self._booked: HashTable[str, Appointment] = HashTable()
        self._trees: HashTable[str, SlotTree] = HashTable()

        for a in schedule.appointments:
            self._booked.put(a.patient_id, a)

        for pr in dataset.providers:
            self._shift_end.put(pr.id, pr.shift_end)
            tree = SlotTree()
            cursor = pr.shift_start
            for a in sorted((a for a in schedule.appointments if a.provider_id == pr.id), key=lambda a: a.start):
                if a.start > cursor:
                    tree.insert(Slot(cursor, a.start, pr.id))
                cursor = max(cursor, a.end)
            if cursor < pr.shift_end:
                tree.insert(Slot(cursor, pr.shift_end, pr.id))
            self._trees.put(pr.id, tree)

    def cancel(self, patient_id: str) -> Appointment:
        """Remove the patient's appointment and return its slot to the tree."""
        appt = self._booked.remove(patient_id)  # KeyError if the patient has no appointment
        tree = self._trees.get(appt.provider_id)
        start, end = appt.start, min(appt.end, self._shift_end.get(appt.provider_id))

        before = tree.latest_before(start)
        if before is not None and before.end == start:
            tree.delete(before)
            start = before.start
        after = tree.earliest_at_or_after(end)
        if after is not None and after.start == end:
            tree.delete(after)
            end = after.end

        tree.insert(Slot(start, end, appt.provider_id))
        return appt

    def rebook(self, patient_id: str, not_before: int) -> Appointment | None:
        """Book the earliest fitting slot across all providers, or None if none fits."""
        if patient_id in self._booked:
            raise ValueError(f"patient {patient_id} already has an appointment")
        p = self._patients.get(patient_id)
        t = max(not_before, p.arrival_time)

        best: tuple[int, str, Slot] | None = None  # (start, provider_id, slot it comes from)
        for pr in self._dataset.providers:
            candidate = self._earliest_fit(self._trees.get(pr.id), t, p.visit_length)
            if candidate is not None and (best is None or (candidate[0], pr.id) < best[:2]):
                best = (candidate[0], pr.id, candidate[1])
        if best is None:
            return None

        start, provider_id, slot = best
        end = start + p.visit_length
        tree = self._trees.get(provider_id)
        tree.delete(slot)
        if slot.start < start:
            tree.insert(Slot(slot.start, start, provider_id))
        if end < slot.end:
            tree.insert(Slot(end, slot.end, provider_id))

        appt = Appointment(
            patient_id=patient_id, provider_id=provider_id, start=start, end=end, wait=start - p.arrival_time, order=0
        )
        self._booked.put(patient_id, appt)
        return appt

    def schedule(self) -> Schedule:
        appts = sorted((self._booked.get(pid) for pid in self._booked.keys()), key=lambda a: (a.start, a.provider_id))
        appointments = [a.model_copy(update={"order": i}) for i, a in enumerate(appts)]
        unserved = [
            p.id
            for p in sorted(self._dataset.patients, key=lambda p: (p.arrival_time, p.id))
            if p.id not in self._booked
        ]
        return Schedule(policy=self._policy, appointments=appointments, unserved=unserved)

    def free_slots(self, provider_id: str) -> list[Slot]:
        return self._trees.get(provider_id).in_order()

    @staticmethod
    def _earliest_fit(tree: SlotTree, t: int, length: int) -> tuple[int, Slot] | None:
        """Earliest (start, slot) in ``tree`` where a visit of ``length`` can begin at or after ``t``."""
        # A slot already open at t: start right at t if the rest of it is long enough
        containing = tree.latest_before(t)
        if containing is not None and containing.end - t >= length:
            return t, containing
        later = tree.earliest_at_or_after(t, min_length=length)
        return (later.start, later) if later is not None else None

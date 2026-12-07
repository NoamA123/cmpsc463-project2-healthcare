"""Efficiency and fairness metrics for one schedule. Owner: Yony.

Must produce exactly what ``fairsched.reference.compute_metrics`` produces,
but using ``selection`` (dselect) and ``inversions`` (merge count) instead of
sorting and O(n^2) loops. Rules:

* Wait stats cover served patients only; if none are served, every number is 0.
* top_k ties are broken by patient_id ascending.
* Fairness service order = served patients by ``appointment.order``, then
  unserved patients in arrival order.
* Reference rankings: arrival = by (arrival_time, id);
  urgency = by (-urgency, arrival_time, id).
* Per-group metrics restrict both the service order and the reference ranking
  to that group's patients. Groups come from ``dataset.meta.groups`` in order.
* total_weighted_wait = sum(weight(p, start) * wait) over served patients.
* provider_utilization = busy minutes / (shift_end - shift_start).
"""

from __future__ import annotations

from fairsched.analytics.inversions import count_inversions, normalized
from fairsched.analytics.selection import dselect, median as select_median, percentile
from fairsched.scheduling.policies import weight
from fairsched.schema import (
    Dataset,
    FairnessStats,
    GroupMetrics,
    Patient,
    PatientWait,
    PolicyMetrics,
    Schedule,
    WaitStats,
    WeightConfig,
)


def _wait_stats(waits: list[tuple[str, int]], k: int) -> WaitStats:
    if not waits:
        return WaitStats(count=0, mean=0.0, median=0.0, p90=0.0, max=0, top_k=[])

    values = [wait for _, wait in waits]
    top_count = min(max(k, 0), len(waits))
    if top_count:
        threshold = dselect(values, len(values) - top_count + 1)
        top = sorted(
            (item for item in waits if item[1] >= threshold),
            key=lambda item: (-item[1], item[0]),
        )[:top_count]
    else:
        top = []

    return WaitStats(
        count=len(values),
        mean=sum(values) / len(values),
        median=select_median(values, "dselect"),
        p90=float(percentile(values, 90, "dselect")),
        max=max(values),
        top_k=[PatientWait(patient_id=patient_id, wait=wait) for patient_id, wait in top],
    )


def _fairness(service_order: list[Patient]) -> FairnessStats:
    n = len(service_order)

    def inversions_vs(reference_key) -> int:
        ranked = sorted(service_order, key=reference_key)
        ranks = {patient.id: rank for rank, patient in enumerate(ranked)}
        return count_inversions([ranks[patient.id] for patient in service_order])

    arrival_inversions = inversions_vs(lambda patient: (patient.arrival_time, patient.id))
    urgency_inversions = inversions_vs(
        lambda patient: (-patient.urgency, patient.arrival_time, patient.id)
    )

    return FairnessStats(
        n=n,
        inversions_vs_arrival=arrival_inversions,
        inversions_vs_urgency=urgency_inversions,
        disagreement_vs_arrival=normalized(arrival_inversions, n),
        disagreement_vs_urgency=normalized(urgency_inversions, n),
    )


def compute_metrics(dataset: Dataset, schedule: Schedule, weights: WeightConfig, top_k: int = 5) -> PolicyMetrics:
    by_id = {patient.id: patient for patient in dataset.patients}
    appointments = sorted(schedule.appointments, key=lambda appointment: appointment.order)

    service_order = (
        [by_id[appointment.patient_id] for appointment in appointments]
        + [by_id[patient_id] for patient_id in schedule.unserved]
    )
    waits = [(appointment.patient_id, appointment.wait) for appointment in appointments]

    busy = {provider.id: 0 for provider in dataset.providers}
    for appointment in appointments:
        busy[appointment.provider_id] += appointment.end - appointment.start

    provider_utilization = {
        provider.id: busy[provider.id] / (provider.shift_end - provider.shift_start)
        for provider in dataset.providers
    }

    per_group = []
    for group in dataset.meta.groups:
        group_order = [patient for patient in service_order if patient.group == group]
        group_waits = [
            (patient_id, wait)
            for patient_id, wait in waits
            if by_id[patient_id].group == group
        ]
        per_group.append(
            GroupMetrics(
                group=group,
                served=len(group_waits),
                unserved=len(group_order) - len(group_waits),
                waits=_wait_stats(group_waits, top_k),
                fairness=_fairness(group_order),
            )
        )

    return PolicyMetrics(
        served=len(appointments),
        unserved=len(schedule.unserved),
        makespan=max((appointment.end for appointment in appointments), default=0),
        total_weighted_wait=sum(
            weight(by_id[appointment.patient_id], appointment.start, weights) * appointment.wait
            for appointment in appointments
        ),
        provider_utilization=provider_utilization,
        waits=_wait_stats(waits, top_k),
        fairness=_fairness(service_order),
        per_group=per_group,
    )

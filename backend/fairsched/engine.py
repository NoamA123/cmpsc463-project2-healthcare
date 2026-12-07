"""Glue between the team's modules and the outside world (API, scripts, tests).

Engine selection via the ``FAIRSCHED_ENGINE`` environment variable:
* ``auto`` (default): use the team's module, fall back to ``reference`` if it
  raises NotImplementedError.
* ``team``: team modules only; NotImplementedError propagates.
* ``reference``: reference implementation only.
"""

from __future__ import annotations

import os
import time
from typing import Callable, TypeVar

from fairsched import reference
from fairsched.analytics import metrics as team_metrics
from fairsched.scheduling import brute_force, simulator
from fairsched.scheduling.rebooking import SlotManager
from fairsched.schema import (
    ActionOutcome,
    Dataset,
    EngineInfo,
    FreeSlot,
    PolicyName,
    PolicyResult,
    RebookAction,
    RebookRequest,
    RebookResponse,
    SimulationRequest,
    SimulationResponse,
    WeightConfig,
)

R = TypeVar("R")


def _pick(team: Callable[[], R], ref: Callable[[], R]) -> tuple[R, str]:
    mode = os.environ.get("FAIRSCHED_ENGINE", "auto")
    if mode == "reference":
        return ref(), "reference"
    try:
        return team(), "team"
    except NotImplementedError:
        if mode == "team":
            raise
        return ref(), "reference"


def run_policy(dataset: Dataset, policy: PolicyName, weights: WeightConfig, top_k: int = 5) -> PolicyResult:
    t0 = time.perf_counter()
    if policy == PolicyName.OPTIMAL:
        schedule, sched_engine = _pick(
            lambda: brute_force.solve_optimal(dataset, weights),
            lambda: reference.solve_optimal(dataset, weights),
        )
    else:
        schedule, sched_engine = _pick(
            lambda: simulator.simulate(dataset, policy, weights),
            lambda: reference.simulate(dataset, policy, weights),
        )
    metrics, analytics_engine = _pick(
        lambda: team_metrics.compute_metrics(dataset, schedule, weights, top_k),
        lambda: reference.compute_metrics(dataset, schedule, weights, top_k),
    )
    return PolicyResult(
        policy=policy,
        schedule=schedule,
        metrics=metrics,
        engine=EngineInfo(scheduler=sched_engine, analytics=analytics_engine),
        runtime_ms=(time.perf_counter() - t0) * 1000,
    )


def _apply(manager: SlotManager, action: RebookAction) -> ActionOutcome:
    pid = action.patient_id
    if action.type == "cancel":
        try:
            appt = manager.cancel(pid)
        except KeyError:
            return ActionOutcome(action=action, ok=False, message=f"{pid} has no appointment to cancel.")
        return ActionOutcome(
            action=action,
            ok=True,
            appointment=appt,
            message=f"Cancelled {pid}; {appt.provider_id} is free {appt.start}-{appt.end}.",
        )

    try:
        appt = manager.rebook(pid, action.not_before)
    except KeyError:
        return ActionOutcome(action=action, ok=False, message=f"Unknown patient {pid}.")
    except ValueError:
        return ActionOutcome(action=action, ok=False, message=f"{pid} already has an appointment; cancel it first.")
    if appt is None:
        return ActionOutcome(
            action=action, ok=False, message=f"No free slot fits {pid}'s visit at or after t={action.not_before}."
        )
    return ActionOutcome(
        action=action,
        ok=True,
        appointment=appt,
        message=f"Rebooked {pid} with {appt.provider_id} at {appt.start}-{appt.end} (wait {appt.wait}).",
    )


def run_rebooking(req: RebookRequest) -> RebookResponse:
    t0 = time.perf_counter()
    manager = SlotManager(req.dataset, req.schedule)
    outcomes = [_apply(manager, a) for a in req.actions]
    schedule = manager.schedule()

    # Rebooked appointments get their final order only once the whole schedule is rebuilt
    final = {a.patient_id: a for a in schedule.appointments}
    for o in outcomes:
        if o.ok and o.action.type == "rebook" and o.action.patient_id in final:
            o.appointment = final[o.action.patient_id]

    metrics, analytics_engine = _pick(
        lambda: team_metrics.compute_metrics(req.dataset, schedule, req.weights, req.top_k),
        lambda: reference.compute_metrics(req.dataset, schedule, req.weights, req.top_k),
    )
    free_slots = [
        FreeSlot(provider_id=s.provider_id, start=s.start, end=s.end)
        for pr in req.dataset.providers
        for s in manager.free_slots(pr.id)
    ]
    result = PolicyResult(
        policy=schedule.policy,
        schedule=schedule,
        metrics=metrics,
        engine=EngineInfo(scheduler="team", analytics=analytics_engine),
        runtime_ms=(time.perf_counter() - t0) * 1000,
    )
    return RebookResponse(result=result, outcomes=outcomes, free_slots=free_slots)


def run_simulation(req: SimulationRequest) -> SimulationResponse:
    return SimulationResponse(
        dataset_name=req.dataset.meta.name,
        weights=req.weights,
        results=[run_policy(req.dataset, p, req.weights, req.top_k) for p in req.policies],
    )

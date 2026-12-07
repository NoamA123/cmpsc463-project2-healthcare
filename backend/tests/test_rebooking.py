from __future__ import annotations

import pytest

from fairsched import reference
from fairsched.datastructures import Slot
from fairsched.scheduling.rebooking import SlotManager
from fairsched.schema import Dataset, PolicyName, WeightConfig


@pytest.fixture
def manager(tiny: Dataset) -> SlotManager:
    # tiny under FIFO: D01 runs P01 0-30, P04 30-35, P05 35-75; D02 runs P02 5-15, P03 15-35, P06 35-50
    return SlotManager(tiny, reference.simulate(tiny, PolicyName.FIFO, WeightConfig()))


def test_initial_gaps(manager: SlotManager):
    assert manager.free_slots("D01") == [Slot(75, 120, "D01")]
    assert manager.free_slots("D02") == [Slot(0, 5, "D02"), Slot(50, 120, "D02")]


def test_cancel_merges_adjacent_free_time(manager: SlotManager):
    appt = manager.cancel("P06")
    assert (appt.start, appt.end) == (35, 50)
    assert manager.free_slots("D02") == [Slot(0, 5, "D02"), Slot(35, 120, "D02")]
    assert "P06" in manager.schedule().unserved


def test_cancel_without_neighbors(manager: SlotManager):
    manager.cancel("P04")
    assert manager.free_slots("D01") == [Slot(30, 35, "D01"), Slot(75, 120, "D01")]
    with pytest.raises(KeyError):
        manager.cancel("P04")


def test_rebook_into_middle_of_slot_and_split(manager: SlotManager):
    manager.cancel("P06")  # P06: arrived 20, visit 15
    appt = manager.rebook("P06", not_before=40)
    assert (appt.provider_id, appt.start, appt.end, appt.wait) == ("D02", 40, 55, 20)
    assert manager.free_slots("D02") == [Slot(0, 5, "D02"), Slot(35, 40, "D02"), Slot(55, 120, "D02")]


def test_rebook_picks_earliest_provider_then_id(manager: SlotManager):
    manager.cancel("P04")  # P04: arrived 12, visit 5; frees D01 30-35
    appt = manager.rebook("P04", not_before=0)
    assert (appt.provider_id, appt.start) == ("D01", 30)


def test_rebook_respects_length_and_arrival(manager: SlotManager):
    manager.cancel("P05")  # P05: arrived 15, visit 40; D01 free 35-120 after merging
    appt = manager.rebook("P05", not_before=0)
    assert (appt.provider_id, appt.start) == ("D01", 35)  # D02's 0-5 gap is too short and before arrival


def test_rebook_none_when_nothing_fits(manager: SlotManager):
    manager.cancel("P05")
    assert manager.rebook("P05", not_before=110) is None
    assert "P05" in manager.schedule().unserved


def test_rebook_rejects_already_booked(manager: SlotManager):
    with pytest.raises(ValueError):
        manager.rebook("P01", not_before=0)


def test_schedule_is_reordered(manager: SlotManager, tiny: Dataset):
    manager.cancel("P01")
    manager.rebook("P01", not_before=60)
    s = manager.schedule()
    assert [a.order for a in s.appointments] == list(range(len(tiny.patients)))
    assert [(a.start, a.provider_id) for a in s.appointments] == sorted((a.start, a.provider_id) for a in s.appointments)
    assert s.unserved == []

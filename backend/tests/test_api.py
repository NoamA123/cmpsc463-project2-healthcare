from __future__ import annotations

from fastapi.testclient import TestClient

from server.app import app

client = TestClient(app)


def test_health():
    assert client.get("/api/health").json()["status"] == "ok"


def test_datasets_and_simulate():
    names = client.get("/api/datasets").json()
    assert "tiny" in names
    ds = client.get("/api/datasets/tiny").json()
    r = client.post("/api/simulate", json={"dataset": ds, "policies": ["fifo", "wspt", "optimal"]})
    assert r.status_code == 200, r.text
    assert [x["policy"] for x in r.json()["results"]] == ["fifo", "wspt", "optimal"]


def test_optimal_rejected_for_large_dataset():
    ds = client.get("/api/datasets/medium").json()
    assert client.post("/api/simulate", json={"dataset": ds, "policies": ["optimal"]}).status_code == 422


def test_generate():
    r = client.post("/api/datasets/generate", json={"n_patients": 20, "n_providers": 2})
    assert r.status_code == 200
    assert len(r.json()["patients"]) == 20


def _fifo_tiny():
    ds = client.get("/api/datasets/tiny").json()
    sim = client.post("/api/simulate", json={"dataset": ds, "policies": ["fifo"]}).json()
    return ds, sim["results"][0]["schedule"]


def test_rebook_cancel_then_rebook():
    ds, schedule = _fifo_tiny()
    actions = [
        {"type": "cancel", "patient_id": "P06"},
        {"type": "rebook", "patient_id": "P06", "not_before": 40},
    ]
    r = client.post("/api/rebook", json={"dataset": ds, "schedule": schedule, "actions": actions})
    assert r.status_code == 200, r.text
    body = r.json()
    assert [o["ok"] for o in body["outcomes"]] == [True, True]
    new = body["outcomes"][1]["appointment"]
    assert (new["provider_id"], new["start"], new["end"]) == ("D02", 40, 55)
    assert new in body["result"]["schedule"]["appointments"]
    assert body["result"]["metrics"]["served"] == 6
    assert {"provider_id": "D02", "start": 35, "end": 40} in body["free_slots"]


def test_rebook_failures_are_reported_not_raised():
    ds, schedule = _fifo_tiny()
    actions = [
        {"type": "rebook", "patient_id": "P01"},
        {"type": "cancel", "patient_id": "P05"},
        {"type": "cancel", "patient_id": "P05"},
        {"type": "rebook", "patient_id": "P05", "not_before": 110},
    ]
    body = client.post("/api/rebook", json={"dataset": ds, "schedule": schedule, "actions": actions}).json()
    assert [o["ok"] for o in body["outcomes"]] == [False, True, False, False]
    assert body["result"]["schedule"]["unserved"] == ["P05"]


def test_rebook_rejects_inconsistent_schedule():
    ds, schedule = _fifo_tiny()
    schedule["appointments"][0]["provider_id"] = "D99"
    r = client.post("/api/rebook", json={"dataset": ds, "schedule": schedule, "actions": [{"type": "cancel", "patient_id": "P01"}]})
    assert r.status_code == 422


def test_unknown_dataset():
    assert client.get("/api/datasets/nope").status_code == 404

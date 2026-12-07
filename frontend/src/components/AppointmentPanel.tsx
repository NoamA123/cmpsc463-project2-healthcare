import { useState } from "react";
import type { PolicyResult, RebookAction, ActionOutcome } from "../api/types";

interface Props {
  result: PolicyResult;
  busy: boolean;
  outcomes: ActionOutcome[];
  onAction: (action: RebookAction) => Promise<void>;
  onReset: () => void;
}

export function AppointmentPanel({
  result,
  busy,
  outcomes,
  onAction,
  onReset
}: Props) {
  const [patient, setPatient] = useState("");
  const [times, setTimes] = useState<Record<string, number>>({});

  const booked = result.schedule.appointments;
  const unserved = result.schedule.unserved;

  return (
    <section className="panel">
      <h2>Appointment Management</h2>

      <p className="muted">
        Manage appointments for the {result.policy.toUpperCase()} schedule.
      </p>

      <div className="appointment-grid">
        <div className="appointment-card">
          <h3>Cancel Appointment</h3>

          <select
            value={patient}
            onChange={(e) => setPatient(e.target.value)}
            disabled={busy}
          >
            <option value="">Select a patient</option>

            {booked.map((appointment) => (
              <option
                key={appointment.patient_id}
                value={appointment.patient_id}
              >
                {appointment.patient_id} — {appointment.provider_id}
                {" "}({appointment.start}–{appointment.end} min)
              </option>
            ))}
          </select>

          <button
            disabled={
              busy ||
              !booked.some((a) => a.patient_id === patient)
            }
            onClick={async () => {
              await onAction({
                type: "cancel",
                patient_id: patient
              });
              setPatient("");
            }}
          >
            Cancel Appointment
          </button>
        </div>

        <div className="appointment-card">
          <h3>Rebook Appointments ({unserved.length})</h3>

          {unserved.length === 0 && (
            <p className="muted">All patients are currently booked.</p>
          )}

          {unserved.map((id) => (
            <div className="rebook-row" key={id}>
              <strong>{id}</strong>

              <label>
                Not Before
                <input
                  type="number"
                  min="0"
                  step="1"
                  value={times[id] ?? 0}
                  disabled={busy}
                  onChange={(e) =>
                    setTimes({
                      ...times,
                      [id]: Math.max(0, Math.floor(Number(e.target.value)))
                    })
                  }
                />
              </label>

              <button
                disabled={busy}
                onClick={() =>
                  onAction({
                    type: "rebook",
                    patient_id: id,
                    not_before: times[id] ?? 0
                  })
                }
              >
                Rebook
              </button>
            </div>
          ))}
        </div>
      </div>

      {outcomes.map((outcome, i) => (
        <div
          key={i}
          className={
            outcome.ok
              ? "appointment-success"
              : "appointment-warning"
          }
        >
          {outcome.message}
        </div>
      ))}

      <button
        className="reset-button"
        disabled={busy}
        onClick={onReset}
      >
        Reset Simulation
      </button>
    </section>
  );
}
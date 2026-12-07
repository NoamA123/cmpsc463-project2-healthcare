import { useCallback, useEffect, useState } from "react";
import { api } from "./api/client";
import type { Dataset, PolicyInfo, PolicyName, SimulationResponse, WeightConfig } from "./api/types";
import { DatasetPanel } from "./components/DatasetPanel";
import { FairnessSummary } from "./components/FairnessSummary";
import { GanttChart } from "./components/GanttChart";
import { GroupWaitChart } from "./components/GroupWaitChart";
import { PolicyComparison } from "./components/PolicyComparison";
import { PolicyPanel } from "./components/PolicyPanel";
import { AppointmentPanel } from "./components/AppointmentPanel";
import type { RebookAction, ActionOutcome } from "./api/types";

const DEFAULT_WEIGHTS: WeightConfig = { urgency_power: 1, group_multipliers: {}, aging_rate: 0 };

export default function App() {
  const [dataset, setDataset] = useState<Dataset | null>(null);
  const [policies, setPolicies] = useState<PolicyInfo[]>([]);
  const [selected, setSelected] = useState<PolicyName[]>(["fifo", "sjf", "urgency", "wspt"]);
  const [weights, setWeights] = useState<WeightConfig>(DEFAULT_WEIGHTS);
  const [response, setResponse] = useState<SimulationResponse | null>(null);
  const [ganttPolicy, setGanttPolicy] = useState<PolicyName | null>(null);
  const [running, setRunning] = useState(false);
  const [error, setError] = useState<string | null>(null);
  
  const [originalResponse, setOriginalResponse] =
    useState<SimulationResponse | null>(null);

  const [outcomes, setOutcomes] =
    useState<ActionOutcome[]>([]);

  const [rebooking, setRebooking] = useState(false);

  useEffect(() => {
    api.policies().then(setPolicies).catch((e) => setError(String(e)));
  }, []);

  const onDataset = useCallback((d: Dataset) => {
    setDataset(d);
    setResponse(null);
    setOriginalResponse(null);
    setOutcomes([]);
    setError(null);
  }, []);

  const run = async () => {
    if (!dataset) return;
    const runnable = selected.filter((p) => {
      const info = policies.find((x) => x.name === p);
      return !info?.max_patients || dataset.patients.length <= info.max_patients;
    });
    setRunning(true);
    setError(null);
    try {
      const res = await api.simulate({ dataset, policies: runnable, weights });
      setResponse(res);
      setOriginalResponse(res);
      setOutcomes([]);
      setGanttPolicy(res.results[0]?.policy ?? null);
    } catch (e) {
      setError(String(e));
    } finally {
      setRunning(false);
    }
  };

  const ganttResult = response?.results.find((r) => r.policy === ganttPolicy);
  const groups = dataset?.meta.groups ?? [];

  const handleAppointment = async (action: RebookAction) => {
    if (!dataset || !ganttResult || !response) return;

    setRebooking(true);
    setError(null);
    setOutcomes([]);

    try {
      const res = await api.rebook({
        dataset,
        schedule: ganttResult.schedule,
        actions: [action],
        weights: response.weights
      });

      setResponse((previous) => {
        if (!previous) return previous;

        return {
          ...previous,
          results: previous.results.map((result) =>
            result.policy === res.result.policy
              ? res.result
              : result
          )
        };
      });

      setOutcomes(res.outcomes);
    } catch (e) {
      setError(String(e));
    } finally {
      setRebooking(false);
    }
  };

  const resetSimulation = () => {
    setResponse(originalResponse);
    setOutcomes([]);
    setError(null);
  };

  return (
    <main>
      <header className="dashboard-header">
        <h1>Fair Appointment Scheduler and Policy Simulator</h1>
        <p>
          Compare healthcare scheduling efficiency and fairness
          across patient groups.
        </p>
      </header>

      {error && <div className="error">{error}</div>}

      <div className="stats-grid">
        <div className="stat-card">
          <span>Total Patients</span>
          <h2>{dataset?.patients.length ?? 0}</h2>
        </div>

        <div className="stat-card">
          <span>Total Providers</span>
          <h2>{dataset?.providers.length ?? 0}</h2>
        </div>

        <div className="stat-card">
          <span>Patient Groups</span>
          <h2>{groups.length}</h2>
        </div>

        <div className="stat-card">
          <span>Selected Policies</span>
          <h2>{selected.length}</h2>
        </div>

      </div>

      <div className="controls">
        <DatasetPanel dataset={dataset} onDataset={onDataset} onError={setError} />
        <PolicyPanel
          dataset={dataset}
          policies={policies}
          selected={selected}
          onSelected={setSelected}
          weights={weights}
          onWeights={setWeights}
          onRun={run}
          running={running || rebooking}
        />
      </div>

      {!response && (
        <section className="panel empty-results">
          <h2>Simulation Results</h2>

          <p className="muted">
            {running
              ? "Running simulation..."
              : "Run a simulation to view scheduling results, performance metrics, and fairness comparisons."}
          </p>
        </section>
      )}

      {response && dataset && (
        <>
          <section className="panel">
            <h2>Schedule timeline</h2>
            <div className="tabs">
              {response.results.map((r) => (
                <button
                  key={r.policy}
                  className={r.policy === ganttPolicy ? "active" : ""}
                  disabled={rebooking || running}
                  onClick={() => {
                    setGanttPolicy(r.policy);
                    setOutcomes([]);
                  }}
                >
                  {r.policy}
                </button>
              ))}
            </div>
            {ganttResult && <GanttChart dataset={dataset} result={ganttResult} />}
          </section>
          
          {ganttResult && (
            <AppointmentPanel
              key={ganttResult.policy}
              result={ganttResult}
              busy={rebooking || running}
              outcomes={outcomes}
              onAction={handleAppointment}
              onReset={resetSimulation}
            />
          )}

          <section className="panel">
            <h2>Policy comparison</h2>
            <PolicyComparison results={response.results} />
          </section>

          <section className="panel">
            <h2>Average wait by group</h2>
            <GroupWaitChart results={response.results} groups={groups} />
          </section>

          <section className="panel">
            <h2>Fairness summary</h2>
            <p className="muted">
              Rank disagreement = inversions between the service order and a reference order, divided by n(n−1)/2. 0% means
              the policy served patients exactly in that order.
            </p>
            <FairnessSummary results={response.results} groups={groups} />
          </section>
        </>
      )}
    </main>
  );
}

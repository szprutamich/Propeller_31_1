import { useEffect, useState } from 'react';
import { listModels, updateModel, simulateFailover, cancelFailover, listActiveSimulations } from '../../services/modelService';
import Button from '../../components/common/Button';

function Models() {
  const [models, setModels] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [savingId, setSavingId] = useState(null);
  // Map of model_id -> { simulation_id, active_until } for active simulations
  const [simulations, setSimulations] = useState({});
  const [simulatingId, setSimulatingId] = useState(null);

  const load = () => {
    setLoading(true);
    Promise.all([listModels(), listActiveSimulations()])
      .then(([modelsData, simsData]) => {
        setModels(modelsData.models ?? []);
        // Rebuild simulations map from backend state so refresh survives
        const simsMap = {};
        for (const sim of simsData.simulations ?? []) {
          if (sim.target_type === 'model') {
            simsMap[sim.target] = {
              simulation_id: sim.simulation_id,
              active_until: sim.active_until,
            };
          }
        }
        setSimulations(simsMap);
      })
      .catch((err) => setError(err.response?.data?.error?.message || err.message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const handleSimulateFailover = async (model) => {
    setSimulatingId(model.model_id);
    try {
      const result = await simulateFailover(model.model_id);
      setSimulations((prev) => ({
        ...prev,
        [model.model_id]: {
          simulation_id: result.simulation_id,
          active_until: result.active_until,
        },
      }));
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setSimulatingId(null);
    }
  };

  const handleCancelFailover = async (model) => {
    const sim = simulations[model.model_id];
    if (!sim) return;
    setSimulatingId(model.model_id);
    try {
      await cancelFailover(sim.simulation_id);
      setSimulations((prev) => {
        const next = { ...prev };
        delete next[model.model_id];
        return next;
      });
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setSimulatingId(null);
    }
  };

  const toggleStatus = async (model) => {
    setSavingId(model.model_id);
    const newStatus = model.status === 'active' ? 'disabled' : 'active';
    try {
      await updateModel(model.model_id, { status: newStatus });
      load();
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setSavingId(null);
    }
  };

  if (loading) return <main><h1>Models</h1><p>Loading...</p></main>;

  return (
    <main>
      <h1>Model Registry</h1>
      {error && <p className="error-text">Error: {error}</p>}
      <table className="data-table">
        <thead>
          <tr>
            <th>Model</th>
            <th>Provider</th>
            <th>Status</th>
            <th>Cost / 1K tokens (in / out)</th>
            <th>NFR Scores (latency / cost / accuracy)</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {models.map((m) => (
            <tr key={m.model_id}>
              <td>{m.display_name || m.model_id}</td>
              <td>{m.provider}</td>
              <td>
                <span className={`badge badge--${m.status === 'active' ? 'success' : 'muted'}`}>
                  {m.status}
                </span>
              </td>
              <td>
                ${Number(m.cost_per_1k_input_tokens_usd ?? 0).toFixed(4)} / ${Number(m.cost_per_1k_output_tokens_usd ?? 0).toFixed(4)}
              </td>
              <td>
                {m.nfr_scores?.latency} / {m.nfr_scores?.cost} / {m.nfr_scores?.accuracy}
              </td>
              <td style={{ display: 'flex', gap: '0.5rem', flexWrap: 'wrap', alignItems: 'center' }}>
                <Button
                  label={savingId === m.model_id ? 'Saving...' : (m.status === 'active' ? 'Disable' : 'Enable')}
                  variant="secondary"
                  disabled={savingId === m.model_id || simulatingId === m.model_id}
                  onClick={() => toggleStatus(m)}
                />
                {simulations[m.model_id] ? (
                  <>
                    <span className="badge badge--warning" title={`Active until ${simulations[m.model_id].active_until}`}>
                      ⚠ Failover Active
                    </span>
                    <Button
                      label={simulatingId === m.model_id ? 'Cancelling...' : 'Cancel Failover'}
                      variant="danger"
                      disabled={simulatingId === m.model_id}
                      onClick={() => handleCancelFailover(m)}
                    />
                  </>
                ) : (
                  <Button
                    label={simulatingId === m.model_id ? 'Simulating...' : 'Simulate Failover'}
                    variant="warning"
                    disabled={simulatingId === m.model_id || m.status !== 'active'}
                    title={m.status !== 'active' ? 'Model must be active to simulate failover' : 'Simulate a failure for 120 seconds'}
                    onClick={() => handleSimulateFailover(m)}
                  />
                )}
              </td>
            </tr>
          ))}
          {models.length === 0 && (
            <tr><td colSpan={6}>No models registered yet.</td></tr>
          )}
        </tbody>
      </table>
    </main>
  );
}

export default Models;

import apiClient from './apiClient';

/** GET /v1/models (API Contract Sec 10) */
export async function listModels() {
  const { data } = await apiClient.get('/v1/models');
  return data; // { models: [...], total }
}

/** PUT /v1/models/{model_id} -- update pricing, NFR scores, or status. */
export async function updateModel(modelId, patch) {
  const { data } = await apiClient.put(`/v1/models/${modelId}`, patch);
  return data;
}

/**
 * GET /v1/admin/simulate-failure
 * Returns all currently active failure simulations from the backend.
 */
export async function listActiveSimulations() {
  const { data } = await apiClient.get('/v1/admin/simulate-failure');
  return data; // { simulations: [...], total }
}

/**
 * POST /v1/admin/simulate-failure
 * Forces a model into a failing state for demo/testing purposes.
 */
export async function simulateFailover(modelId, { failureMode = 'error', durationSeconds = 300, reason = 'Admin-triggered failover simulation' } = {}) {
  const { data } = await apiClient.post('/v1/admin/simulate-failure', {
    target_type: 'model',
    target: modelId,
    failure_mode: failureMode,
    duration_seconds: durationSeconds,
    reason,
  });
  return data; // { simulation_id, target, failure_mode, active_from, active_until, audit_id }
}

/**
 * DELETE /v1/admin/simulate-failure/{simulation_id}
 * Cancels an active failure simulation.
 */
export async function cancelFailover(simulationId) {
  const { data } = await apiClient.delete(`/v1/admin/simulate-failure/${simulationId}`);
  return data; // { cancelled, simulation_id }
}

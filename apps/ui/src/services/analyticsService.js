import apiClient from './apiClient';

/**
 * GET /v1/analytics/metrics (API Contract Sec 9) -- the primary Cost & Token
 * NFR view: kpis.estimated_cost_usd, kpis.total_tokens, plus per-model/
 * per-tier breakdowns and a time series for charting.
 */
export async function getMetrics({ window = '24h', model, provider, tier } = {}) {
  const { data } = await apiClient.get('/v1/analytics/metrics', {
    params: { window, model, provider, tier }
  });
  return data;
}

/** POST /v1/analytics/chat -- NL -> SQL -> summary conversational analytics. */
export async function askAnalytics(question, sessionId, history = []) {
  const { data } = await apiClient.post('/v1/analytics/chat', {
    question,
    session_id: sessionId,
    conversation_history: history
  });
  return data;
}

/** GET /v1/analytics/export?format=csv */
export function exportMetricsUrl({ window = '24h' } = {}) {
  const base = apiClient.defaults.baseURL;
  return `${base}/v1/analytics/export?format=csv&window=${window}`;
}

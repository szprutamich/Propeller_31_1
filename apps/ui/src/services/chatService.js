import axios from 'axios';

// NOTE: POST /v1/chat/completions (the gateway's actual data-plane endpoint)
// is authenticated with a per-application API key (Authorization: Bearer
// <api_key>), NOT the admin/config JWT used elsewhere in this app (API
// Contract Sec 5 vs Sec 2). The Playground page lets the operator paste one
// of the API keys issued via the Users page, so we use a bare axios call
// with an explicit header instead of the shared apiClient (which always
// injects the JWT and would redirect to /login on a 401 from an unrelated
// concern).
const baseURL = import.meta.env.VITE_API_BASE_URL ?? 'http://localhost:8000';

export async function createChatCompletion({ apiKey, message, nfr = {}, modelPreference }) {
  const headers = { Authorization: `Bearer ${apiKey}` };
  if (nfr.latency) headers['X-NFR-Latency'] = nfr.latency;
  if (nfr.cost) headers['X-NFR-Cost'] = nfr.cost;
  if (nfr.accuracy) headers['X-NFR-Accuracy'] = nfr.accuracy;
  if (modelPreference) headers['X-Model-Preference'] = modelPreference;

  const { data } = await axios.post(
    `${baseURL}/v1/chat/completions`,
    { messages: [{ role: 'user', content: message }] },
    { headers }
  );
  return data;
}

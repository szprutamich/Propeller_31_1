import apiClient from './apiClient';

/** GET /v1/users (API Contract Sec 12) -- includes usage_today.cost_usd/tokens per user. */
export async function listUsers({ tier, status = 'active' } = {}) {
  const { data } = await apiClient.get('/v1/users', { params: { tier, status } });
  return data; // { users: [...], total }
}

/** POST /v1/users -- returns the plaintext api_key once. */
export async function createUser({ displayName, contactEmail, tier, apiKeyExpiresDays }) {
  const { data } = await apiClient.post('/v1/users', {
    display_name: displayName,
    contact_email: contactEmail,
    tier,
    api_key_expires_days: apiKeyExpiresDays
  });
  return data;
}

/** PUT /v1/users/{id}/tier */
export async function updateTier(userId, tier, changeReason) {
  const { data } = await apiClient.put(`/v1/users/${userId}/tier`, { tier, change_reason: changeReason });
  return data;
}

/** POST /v1/users/{id}/api-key/rotate */
export async function rotateApiKey(userId, gracePeriodMinutes = 30) {
  const { data } = await apiClient.post(`/v1/users/${userId}/api-key/rotate`, {
    grace_period_minutes: gracePeriodMinutes
  });
  return data;
}

/** DELETE /v1/users/{id}/api-key */
export async function revokeApiKey(userId) {
  const { data } = await apiClient.delete(`/v1/users/${userId}/api-key`);
  return data;
}

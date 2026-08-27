import apiClient from './apiClient';

/**
 * POST /v1/auth/login (API Contract Sec 2 POC login) -- returns a JWT used by
 * every subsequent Admin/Config/Analytics call.
 */
export async function login(email, password) {
  const { data } = await apiClient.post('/v1/auth/login', { email, password });
  return data; // { access_token, token_type, role, expires_at }
}

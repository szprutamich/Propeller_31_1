import apiClient from './apiClient';

/** GET /v1/cache/stats (API Contract Sec 8) -- semantic cache hit-rate/cost-savings NFR view. */
export async function getCacheStats() {
  const { data } = await apiClient.get('/v1/cache/stats');
  return data;
}

/** DELETE /v1/cache */
export async function invalidateCache(invalidationType = 'all', pattern, entryId, reason) {
  const { data } = await apiClient.delete('/v1/cache', {
    data: { invalidation_type: invalidationType, pattern, entry_id: entryId, reason }
  });
  return data;
}

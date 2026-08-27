import { useEffect, useState } from 'react';
import { listUsers, createUser, updateTier, rotateApiKey, revokeApiKey } from '../../services/userService';
import Button from '../../components/common/Button';

const TIERS = ['free', 'pro', 'enterprise'];

function NewUserForm({ onCreated }) {
  const [displayName, setDisplayName] = useState('');
  const [contactEmail, setContactEmail] = useState('');
  const [tier, setTier] = useState('free');
  const [submitting, setSubmitting] = useState(false);
  const [error, setError] = useState(null);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setSubmitting(true);
    setError(null);
    try {
      const res = await createUser({ displayName, contactEmail, tier, apiKeyExpiresDays: 365 });
      onCreated(res);
      setDisplayName('');
      setContactEmail('');
      setTier('free');
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setSubmitting(false);
    }
  };

  return (
    <form className="inline-form" onSubmit={handleSubmit}>
      <input placeholder="Display name" value={displayName} onChange={(e) => setDisplayName(e.target.value)} required />
      <input placeholder="Contact email" type="email" value={contactEmail} onChange={(e) => setContactEmail(e.target.value)} required />
      <select value={tier} onChange={(e) => setTier(e.target.value)}>
        {TIERS.map((t) => <option key={t} value={t}>{t}</option>)}
      </select>
      <Button type="submit" label={submitting ? 'Creating...' : 'Create User'} disabled={submitting} />
      {error && <span className="error-text">{error}</span>}
    </form>
  );
}

function Users() {
  const [users, setUsers] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);
  const [newKeyInfo, setNewKeyInfo] = useState(null);
  const [busyId, setBusyId] = useState(null);

  const load = () => {
    setLoading(true);
    listUsers({ status: undefined })
      .then((data) => setUsers(data.users ?? []))
      .catch((err) => setError(err.response?.data?.error?.message || err.message))
      .finally(() => setLoading(false));
  };

  useEffect(load, []);

  const handleCreated = (res) => {
    setNewKeyInfo(res);
    load();
  };

  const handleTierChange = async (user, newTier) => {
    setBusyId(user.user_id);
    try {
      await updateTier(user.user_id, newTier, 'Changed from Users & Keys console');
      load();
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setBusyId(null);
    }
  };

  const handleRotate = async (user) => {
    setBusyId(user.user_id);
    try {
      const res = await rotateApiKey(user.user_id);
      setNewKeyInfo({ ...res, api_key: res.new_api_key, api_key_prefix: res.new_api_key_prefix, display_name: user.display_name });
      load();
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setBusyId(null);
    }
  };

  const handleRevoke = async (user) => {
    if (!window.confirm(`Revoke API key for ${user.display_name}? This cannot be undone.`)) return;
    setBusyId(user.user_id);
    try {
      await revokeApiKey(user.user_id);
      load();
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
    } finally {
      setBusyId(null);
    }
  };

  if (loading) return <main><h1>Users &amp; Keys</h1><p>Loading...</p></main>;

  return (
    <main>
      <h1>Users &amp; API Keys</h1>
      {error && <p className="error-text">Error: {error}</p>}

      <section className="panel">
        <h2>Create User</h2>
        <NewUserForm onCreated={handleCreated} />
      </section>

      {newKeyInfo && (
        <section className="panel panel--highlight">
          <h2>API Key (shown once — copy it now)</h2>
          <p><strong>{newKeyInfo.display_name}</strong></p>
          <code className="api-key-display">{newKeyInfo.api_key}</code>
          <p className="hint">Prefix: {newKeyInfo.api_key_prefix}</p>
          <Button label="Dismiss" variant="secondary" onClick={() => setNewKeyInfo(null)} />
        </section>
      )}

      <table className="data-table">
        <thead>
          <tr>
            <th>User</th>
            <th>Tier</th>
            <th>Status</th>
            <th>Key Prefix</th>
            <th>Usage today (req / tokens / cost)</th>
            <th>Actions</th>
          </tr>
        </thead>
        <tbody>
          {users.map((u) => (
            <tr key={u.user_id}>
              <td>{u.display_name}</td>
              <td>
                <select
                  value={u.tier}
                  disabled={busyId === u.user_id}
                  onChange={(e) => handleTierChange(u, e.target.value)}
                >
                  {TIERS.map((t) => <option key={t} value={t}>{t}</option>)}
                </select>
              </td>
              <td><span className={`badge badge--${u.status === 'active' ? 'success' : 'muted'}`}>{u.status}</span></td>
              <td><code>{u.api_key_prefix}</code></td>
              <td>
                {u.usage_today?.requests ?? 0} / {u.usage_today?.tokens ?? 0} / ${(u.usage_today?.cost_usd ?? 0).toFixed(4)}
              </td>
              <td className="actions-cell">
                <Button label="Rotate Key" variant="secondary" disabled={busyId === u.user_id} onClick={() => handleRotate(u)} />
                <Button label="Revoke" variant="secondary" disabled={busyId === u.user_id} onClick={() => handleRevoke(u)} />
              </td>
            </tr>
          ))}
          {users.length === 0 && (
            <tr><td colSpan={6}>No users yet.</td></tr>
          )}
        </tbody>
      </table>
    </main>
  );
}

export default Users;

import { useState } from 'react';
import { createChatCompletion } from '../../services/chatService';
import Button from '../../components/common/Button';

function Playground() {
  const [apiKey, setApiKey] = useState(localStorage.getItem('playground_api_key') || '');
  const [message, setMessage] = useState('What is the capital of France?');
  const [latency, setLatency] = useState('medium');
  const [cost, setCost] = useState('medium');
  const [accuracy, setAccuracy] = useState('standard');
  const [modelPreference, setModelPreference] = useState('');
  const [response, setResponse] = useState(null);
  const [error, setError] = useState(null);
  const [loading, setLoading] = useState(false);
  const [history, setHistory] = useState([]);

  const handleSubmit = async (e) => {
    e.preventDefault();
    setError(null);
    setLoading(true);
    localStorage.setItem('playground_api_key', apiKey);
    try {
      const data = await createChatCompletion({
        apiKey,
        message,
        nfr: { latency, cost, accuracy },
        modelPreference: modelPreference || undefined,
      });
      setResponse(data);
      setHistory((h) => [{ message, data }, ...h].slice(0, 10));
    } catch (err) {
      setError(err.response?.data?.error?.message || err.message);
      setResponse(null);
    } finally {
      setLoading(false);
    }
  };

  return (
    <main>
      <h1>Playground</h1>
      <p className="hint">
        Test the gateway&apos;s NFR-driven model selection, semantic caching, and failover live.
        Paste an API key issued from the Users &amp; Keys page (Authorization: Bearer &lt;api_key&gt;).
      </p>

      <form className="playground-form" onSubmit={handleSubmit}>
        <label>
          API Key
          <input
            type="password"
            placeholder="app_..."
            value={apiKey}
            onChange={(e) => setApiKey(e.target.value)}
            required
          />
        </label>

        <label>
          Message
          <textarea
            rows={3}
            value={message}
            onChange={(e) => setMessage(e.target.value)}
            required
          />
        </label>

        <div className="nfr-row">
          <label>
            X-NFR-Latency
            <select value={latency} onChange={(e) => setLatency(e.target.value)}>
              <option value="low">low (fastest)</option>
              <option value="medium">medium</option>
              <option value="high">high (tolerant)</option>
            </select>
          </label>
          <label>
            X-NFR-Cost
            <select value={cost} onChange={(e) => setCost(e.target.value)}>
              <option value="low">low (cheapest)</option>
              <option value="medium">medium</option>
              <option value="high">high (budget ok)</option>
            </select>
          </label>
          <label>
            X-NFR-Accuracy
            <select value={accuracy} onChange={(e) => setAccuracy(e.target.value)}>
              <option value="standard">standard</option>
              <option value="high">high</option>
              <option value="critical">critical (best quality)</option>
            </select>
          </label>
          {/*<label>
            X-Model-Preference (optional)
            <input
              placeholder="e.g. mistral-7b"
              value={modelPreference}
              onChange={(e) => setModelPreference(e.target.value)}
            />
          </label>*/}
        </div>

        <Button type="submit" label={loading ? 'Sending...' : 'Send'} disabled={loading} />
      </form>

      {error && <p className="error-text">Error: {error}</p>}

      {response && (
        <section className="panel">
          <h2>Response</h2>
          <p className="assistant-reply">{response.choices?.[0]?.message?.content}</p>
          <div className="kpi-grid kpi-grid--secondary">
            <div className="kpi-card">
              <div className="kpi-card__label">Model used</div>
              <div className="kpi-card__value kpi-card__value--sm">{response.model}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-card__label">Cost (USD)</div>
              <div className="kpi-card__value kpi-card__value--sm">${response.metadata?.cost_usd?.toFixed(6)}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-card__label">Tokens (prompt/completion/total)</div>
              <div className="kpi-card__value kpi-card__value--sm">
                {response.usage?.prompt_tokens} / {response.usage?.completion_tokens} / {response.usage?.total_tokens}
              </div>
            </div>
            <div className="kpi-card">
              <div className="kpi-card__label">Latency</div>
              <div className="kpi-card__value kpi-card__value--sm">{response.metadata?.latency_ms} ms</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-card__label">Cache hit</div>
              <div className="kpi-card__value kpi-card__value--sm">{response.metadata?.cache_hit ? 'Yes' : 'No'}</div>
            </div>
            <div className="kpi-card">
              <div className="kpi-card__label">Failover attempts</div>
              <div className="kpi-card__value kpi-card__value--sm">{response.metadata?.failover_attempts}</div>
            </div>
          </div>
          <p className="hint">Selection reason: {response.metadata?.selected_reason}</p>
        </section>
      )}

      {history.length > 0 && (
        <section className="panel">
          <h2>Recent requests (this session)</h2>
          <table className="data-table">
            <thead>
              <tr><th>Message</th><th>Model</th><th>Cost</th><th>Tokens</th><th>Latency</th><th>Cache</th></tr>
            </thead>
            <tbody>
              {history.map((h, idx) => (
                <tr key={idx}>
                  <td>{h.message.slice(0, 40)}</td>
                  <td>{h.data.model}</td>
                  <td>${h.data.metadata?.cost_usd?.toFixed(6)}</td>
                  <td>{h.data.usage?.total_tokens}</td>
                  <td>{h.data.metadata?.latency_ms} ms</td>
                  <td>{h.data.metadata?.cache_hit ? 'Hit' : 'Miss'}</td>
                </tr>
              ))}
            </tbody>
          </table>
        </section>
      )}
    </main>
  );
}

export default Playground;

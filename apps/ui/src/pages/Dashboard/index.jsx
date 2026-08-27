import { useEffect, useState } from 'react';
import {
  ResponsiveContainer, LineChart, Line, BarChart, Bar,
  XAxis, YAxis, CartesianGrid, Tooltip, Legend, PieChart, Pie, Cell,
} from 'recharts';
import { getMetrics, exportMetricsUrl } from '../../services/analyticsService';
import { getCacheStats } from '../../services/cacheService';
import Button from '../../components/common/Button';

const COLORS = ['#1e40af', '#2563eb', '#3b82f6', '#60a5fa', '#93c5fd', '#bfdbfe'];

function Kpi({ label, value, sub }) {
  return (
    <div className="kpi-card">
      <div className="kpi-card__label">{label}</div>
      <div className="kpi-card__value">{value}</div>
      {sub && <div className="kpi-card__sub">{sub}</div>}
    </div>
  );
}

function Dashboard() {
  const [window_, setWindow] = useState('24h');
  const [metrics, setMetrics] = useState(null);
  const [cacheStats, setCacheStats] = useState(null);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState(null);

  useEffect(() => {
    let active = true;
    setLoading(true);
    setError(null);
    Promise.all([getMetrics({ window: window_ }), getCacheStats()])
      .then(([m, c]) => {
        if (!active) return;
        setMetrics(m);
        setCacheStats(c);
      })
      .catch((err) => active && setError(err.response?.data?.error?.message || err.message))
      .finally(() => active && setLoading(false));
    return () => { active = false; };
  }, [window_]);

  if (loading) return <main><h1>Dashboard</h1><p>Loading metrics...</p></main>;
  if (error) return <main><h1>Dashboard</h1><p className="error-text">Error: {error}</p></main>;

  const kpis = metrics?.kpis ?? {};

  return (
    <main>
      <div className="page-header">
        <h1>Cost &amp; Token Dashboard</h1>
        <div className="page-header__actions">
          <select value={window_} onChange={(e) => setWindow(e.target.value)}>
            <option value="1h">Last 1 hour</option>
            <option value="24h">Last 24 hours</option>
            <option value="7d">Last 7 days</option>
            <option value="30d">Last 30 days</option>
          </select>
          <a href={exportMetricsUrl({ window: window_ })} target="_blank" rel="noreferrer">
            <Button label="Export CSV" variant="secondary" />
          </a>
        </div>
      </div>

      <section className="kpi-grid">
        <Kpi label="Total Requests" value={kpis.total_requests ?? 0} />
        <Kpi label="Estimated Cost (USD)" value={`$${(kpis.estimated_cost_usd ?? 0).toFixed(4)}`} />
        <Kpi label="Total Tokens" value={kpis.total_tokens ?? 0} />
        <Kpi label="Cache Hit Rate" value={`${kpis.cache_hit_rate_percent ?? 0}%`} sub={`Est. savings $${(kpis.estimated_savings_usd ?? 0).toFixed(4)}`} />
        <Kpi label="Avg Latency" value={`${kpis.average_latency_ms ?? 0} ms`} />
        <Kpi label="P95 / P99 Latency" value={`${kpis.p95_latency_ms ?? 0} / ${kpis.p99_latency_ms ?? 0} ms`} />
        <Kpi label="Error Rate" value={`${kpis.error_rate_percent ?? 0}%`} />
        <Kpi label="Active Models" value={kpis.active_models ?? 0} />
      </section>

      {cacheStats && (
        <section className="kpi-grid kpi-grid--secondary">
          <Kpi label="Semantic Cache Entries" value={cacheStats.total_entries ?? 0} />
          <Kpi label="Cache Hit Rate (lifetime)" value={`${cacheStats.hit_rate_percent ?? 0}%`} />
          <Kpi label="Cache Cost Saved (USD)" value={`$${(cacheStats.estimated_cost_saved_usd ?? 0).toFixed(4)}`} />
        </section>
      )}

      <section className="chart-grid">
        <div className="chart-card">
          <h2>Requests &amp; P95 Latency over time</h2>
          <ResponsiveContainer width="100%" height={280}>
            <LineChart data={metrics?.time_series ?? []}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="timestamp" tick={{ fontSize: 10 }} />
              <YAxis yAxisId="left" />
              <YAxis yAxisId="right" orientation="right" />
              <Tooltip />
              <Legend />
              <Line yAxisId="left" type="monotone" dataKey="requests" stroke="#1e40af" name="Requests" />
              <Line yAxisId="right" type="monotone" dataKey="p95_latency_ms" stroke="#f97316" name="P95 Latency (ms)" />
            </LineChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card">
          <h2>Model Distribution (by requests)</h2>
          <ResponsiveContainer width="100%" height={280}>
            <PieChart>
              <Pie
                data={metrics?.model_distribution ?? []}
                dataKey="request_count"
                nameKey="model"
                cx="50%" cy="50%" outerRadius={100}
                label={({ model, percent }) => `${model} ${(percent * 100).toFixed(0)}%`}
              >
                {(metrics?.model_distribution ?? []).map((_, idx) => (
                  <Cell key={idx} fill={COLORS[idx % COLORS.length]} />
                ))}
              </Pie>
              <Tooltip />
            </PieChart>
          </ResponsiveContainer>
        </div>

        <div className="chart-card chart-card--wide">
          <h2>Requests by Tier</h2>
          <ResponsiveContainer width="100%" height={260}>
            <BarChart data={metrics?.tier_distribution ?? []}>
              <CartesianGrid strokeDasharray="3 3" />
              <XAxis dataKey="tier" />
              <YAxis />
              <Tooltip />
              <Bar dataKey="request_count" fill="#2563eb" name="Requests" />
            </BarChart>
          </ResponsiveContainer>
        </div>
      </section>
    </main>
  );
}

export default Dashboard;

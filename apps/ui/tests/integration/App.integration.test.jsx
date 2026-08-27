import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { MemoryRouter } from 'react-router-dom';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import App from '../../src/App';
import * as authService from '../../src/services/authService';
import * as analyticsService from '../../src/services/analyticsService';
import * as cacheService from '../../src/services/cacheService';

vi.mock('../../src/services/authService');
vi.mock('../../src/services/analyticsService');
vi.mock('../../src/services/cacheService');

describe('App Integration', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
    analyticsService.getMetrics.mockResolvedValue({
      window: '24h',
      kpis: {
        total_requests: 10,
        estimated_cost_usd: 0.05,
        total_tokens: 1200,
        cache_hit_rate_percent: 20,
        estimated_savings_usd: 0.01,
        average_latency_ms: 300,
        p95_latency_ms: 500,
        p99_latency_ms: 600,
        error_rate_percent: 0,
        active_models: 6,
      },
      model_distribution: [],
      tier_distribution: [],
      time_series: [],
    });
    analyticsService.exportMetricsUrl.mockReturnValue('http://localhost:8000/v1/analytics/export?format=csv');
    cacheService.getCacheStats.mockResolvedValue({
      total_entries: 5,
      hit_rate_percent: 20,
      estimated_cost_saved_usd: 0.01,
    });
  });

  it('logs in and lands on the dashboard with KPIs rendered', async () => {
    authService.login.mockResolvedValue({
      access_token: 'fake-jwt',
      token_type: 'bearer',
      role: 'admin',
    });

    render(
      <MemoryRouter initialEntries={['/login']}>
        <App />
      </MemoryRouter>
    );

    fireEvent.change(screen.getByPlaceholderText(/email/i), { target: { value: 'admin@example.com' } });
    fireEvent.change(screen.getByPlaceholderText(/password/i), { target: { value: 'secret' } });
    fireEvent.click(screen.getByRole('button', { name: /login/i }));

    await waitFor(() => {
      expect(screen.getByRole('heading', { name: /cost & token dashboard/i })).toBeInTheDocument();
    });

    expect(screen.getByText('$0.0500')).toBeInTheDocument();
    expect(screen.getByText('1200')).toBeInTheDocument();
  });

  it('redirects unauthenticated navigation attempts back to /login', () => {
    render(
      <MemoryRouter initialEntries={['/models']}>
        <App />
      </MemoryRouter>
    );
    expect(screen.getByRole('heading', { name: /sign in/i })).toBeInTheDocument();
  });
});

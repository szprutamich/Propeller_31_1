import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import Users from '../../src/pages/Users';
import * as userService from '../../src/services/userService';

vi.mock('../../src/services/userService');

const sampleUser = {
  user_id: 'user_abc',
  display_name: 'Acme Corp',
  tier: 'free',
  status: 'active',
  api_key_prefix: 'app_ab12',
  quota: { daily_limit: 1000, monthly_limit: 30000, daily_used: 5, daily_remaining: 995, daily_reset_at: '2026-09-02T00:00:00Z' },
  usage_today: { requests: 5, tokens: 500, cost_usd: 0.002 },
  created_at: '2026-09-01T00:00:00Z',
  updated_at: '2026-09-01T00:00:00Z',
};

describe('Users page', () => {
  beforeEach(() => {
    vi.clearAllMocks();
    userService.listUsers.mockResolvedValue({ users: [sampleUser], total: 1 });
  });

  it('lists existing users with usage-today cost/token figures', async () => {
    render(<Users />);
    await waitFor(() => expect(screen.getByText('Acme Corp')).toBeInTheDocument());
    expect(screen.getByText(/5 \/ 500 \/ \$0.0020/)).toBeInTheDocument();
  });

  it('creates a user and displays the one-time API key banner', async () => {
    userService.createUser.mockResolvedValue({
      user_id: 'user_new',
      display_name: 'New Co',
      tier: 'free',
      api_key: 'app_plaintextkey123',
      api_key_prefix: 'app_plai',
      created_at: '2026-09-01T00:00:00Z',
    });

    render(<Users />);
    await waitFor(() => expect(screen.getByText('Acme Corp')).toBeInTheDocument());

    fireEvent.change(screen.getByPlaceholderText(/display name/i), { target: { value: 'New Co' } });
    fireEvent.change(screen.getByPlaceholderText(/contact email/i), { target: { value: 'new@co.com' } });
    fireEvent.click(screen.getByRole('button', { name: /create user/i }));

    await waitFor(() => {
      expect(screen.getByText('app_plaintextkey123')).toBeInTheDocument();
    });
    expect(userService.createUser).toHaveBeenCalledWith(
      expect.objectContaining({ displayName: 'New Co', contactEmail: 'new@co.com', tier: 'free' })
    );
  });

  it('rotates an API key and refreshes the list', async () => {
    userService.rotateApiKey.mockResolvedValue({
      user_id: 'user_abc',
      new_api_key: 'app_rotatedkey456',
      new_api_key_prefix: 'app_rota',
      previous_key_revokes_at: '2026-09-01T01:00:00Z',
      audit_id: 'audit_1',
    });

    render(<Users />);
    await waitFor(() => expect(screen.getByText('Acme Corp')).toBeInTheDocument());

    fireEvent.click(screen.getByRole('button', { name: /rotate key/i }));

    await waitFor(() => {
      expect(screen.getByText('app_rotatedkey456')).toBeInTheDocument();
    });
    expect(userService.rotateApiKey).toHaveBeenCalledWith('user_abc');
  });
});

import { render, screen, fireEvent, waitFor } from '@testing-library/react';
import { describe, it, expect, vi, beforeEach } from 'vitest';
import Playground from '../../src/pages/Playground';
import * as chatService from '../../src/services/chatService';

vi.mock('../../src/services/chatService');

describe('Playground page', () => {
  beforeEach(() => {
    localStorage.clear();
    vi.clearAllMocks();
  });

  it('submits a chat completion and renders cost/token/latency metadata', async () => {
    chatService.createChatCompletion.mockResolvedValue({
      id: 'chatcmpl_123',
      model: 'mistral-7b-instruct',
      provider: 'openrouter',
      choices: [{ index: 0, message: { role: 'assistant', content: 'Paris.' }, finish_reason: 'stop' }],
      usage: { prompt_tokens: 12, completion_tokens: 4, total_tokens: 16 },
      metadata: {
        cache_hit: false,
        latency_ms: 245,
        cost_usd: 0.000123,
        failover_attempts: 0,
        selected_model: 'mistral-7b-instruct',
        selected_provider: 'openrouter',
        selected_reason: 'best weighted NFR match',
      },
    });

    render(<Playground />);

    fireEvent.change(screen.getByPlaceholderText(/app_/i), { target: { value: 'app_test_key' } });
    fireEvent.click(screen.getByRole('button', { name: /send/i }));

    await waitFor(() => {
      expect(screen.getByText('Paris.')).toBeInTheDocument();
    });

    expect(chatService.createChatCompletion).toHaveBeenCalledWith(
      expect.objectContaining({
        apiKey: 'app_test_key',
        nfr: { latency: 'medium', cost: 'medium', accuracy: 'medium' },
      })
    );

    expect(screen.getByText('mistral-7b-instruct')).toBeInTheDocument();
    expect(screen.getByText('$0.000123')).toBeInTheDocument();
    expect(screen.getByText('12 / 4 / 16')).toBeInTheDocument();
  });

  it('shows an error message when the gateway call fails', async () => {
    chatService.createChatCompletion.mockRejectedValue({
      response: { data: { error: { message: 'All models unavailable' } } },
    });

    render(<Playground />);
    fireEvent.change(screen.getByPlaceholderText(/app_/i), { target: { value: 'app_test_key' } });
    fireEvent.click(screen.getByRole('button', { name: /send/i }));

    await waitFor(() => {
      expect(screen.getByText(/All models unavailable/i)).toBeInTheDocument();
    });
  });
});

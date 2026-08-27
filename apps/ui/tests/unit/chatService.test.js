import { describe, it, expect, vi, beforeEach } from 'vitest';
import axios from 'axios';
import { createChatCompletion } from '../../src/services/chatService';

vi.mock('axios');

describe('chatService.createChatCompletion', () => {
  beforeEach(() => {
    vi.clearAllMocks();
  });

  it('sends the Authorization header and all X-NFR-* headers', async () => {
    axios.post.mockResolvedValue({ data: { id: 'chatcmpl_1' } });

    await createChatCompletion({
      apiKey: 'app_key_1',
      message: 'hello',
      nfr: { latency: 'low', cost: 'high', accuracy: 'standard' },
      modelPreference: 'gemma-7b',
    });

    expect(axios.post).toHaveBeenCalledWith(
      expect.stringContaining('/v1/chat/completions'),
      { messages: [{ role: 'user', content: 'hello' }] },
      {
        headers: {
          Authorization: 'Bearer app_key_1',
          'X-NFR-Latency': 'low',
          'X-NFR-Cost': 'high',
          'X-NFR-Accuracy': 'standard',
          'X-Model-Preference': 'gemma-7b',
        },
      }
    );
  });

  it('omits optional NFR/model-preference headers when not provided', async () => {
    axios.post.mockResolvedValue({ data: { id: 'chatcmpl_2' } });

    await createChatCompletion({ apiKey: 'app_key_2', message: 'hi' });

    expect(axios.post).toHaveBeenCalledWith(
      expect.any(String),
      expect.any(Object),
      { headers: { Authorization: 'Bearer app_key_2' } }
    );
  });
});

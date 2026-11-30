import { act, fireEvent, render, screen, waitFor, within } from '@testing-library/react';
import { beforeEach, describe, expect, it, vi } from 'vitest';
import App from '../App';

const LANGS = [
  ['hi-IN', 'Hindi', 'हिन्दी'], ['kn-IN', 'Kannada', 'ಕನ್ನಡ'], ['en-IN', 'English', 'English'], ['ta-IN', 'Tamil', 'தமிழ்'],
  ['te-IN', 'Telugu', 'తెలుగు'], ['ml-IN', 'Malayalam', 'മലയാളം'], ['mr-IN', 'Marathi', 'मराठी'], ['bn-IN', 'Bengali', 'বাংলা'],
  ['gu-IN', 'Gujarati', 'ગુજરાતી'], ['pa-IN', 'Punjabi', 'ਪੰਜਾਬੀ'], ['od-IN', 'Odia', 'ଓଡ଼ିଆ'],
].map(([code, name, native_name]) => ({ code, name, native_name }));

const SUMMARY = { sales_today: 300, sales_yesterday: 100, bills_today: 1, expenses_today: 50, gross_profit_today: 40,
  credit_outstanding: 300, customers_owing: 1, low_stock_count: 1 };

let calls;
function mockApi(overrides = {}) {
  calls = [];
  const routes = {
    '/api/languages': () => LANGS,
    '/api/dashboard/summary': () => SUMMARY,
    '/api/dashboard/trend': () => Array.from({ length: 7 }, (_, i) => ({ date: `2026-11-${24 + i}`, sales: i * 50, expenses: i * 5 })),
    '/api/dashboard/top-products': () => [{ name: 'Rice', unit: 'kg', qty: 5, revenue: 300 }],
    '/api/dashboard/low-stock': () => [{ id: 1, name: 'Tea Powder', unit: 'kg', stock_qty: 2, reorder_level: 3, low: 1 }],
    '/api/dashboard/credit': () => [{ id: 1, name: 'Ramesh', phone: null, balance: 300, last_activity: '2026-11-30 10:00:00' }],
    '/api/connectors': () => [
      { slug: 'gmail', name: 'Gmail', description: 'Email yourself reports.', icon: 'mail', configured: false, connected: false, account: null, config: {}, configurable: ['allowed_recipients'], tools: [{ slug: 'GMAIL_SEND_EMAIL', description: 'Send an email. Only approved.', read_only: false }] },
    ],
    ...overrides,
  };
  globalThis.fetch = vi.fn(async (url, options = {}) => {
    const path = String(url).split('?')[0];
    calls.push({ path, options });
    const handler = routes[path];
    if (!handler) return { ok: false, status: 404, json: async () => ({ error: { message: `no mock for ${path}` } }) };
    const body = handler(options);
    if (body && body.__status) return { ok: false, status: body.__status, json: async () => ({ error: body.error }) };
    return { ok: true, status: 200, json: async () => body };
  });
}

function open(path) {
  window.history.pushState({}, '', path);
  return render(<App />);
}

const REPLY = { text: '100 kilos of rice left.', kind: 'read', language: 'en-IN', mode: 'assistant', ok: true, sql: [],
  artifacts: [{ type: 'metric', title: 'Rice stock', label: 'rice_kg', value: 100 }] };

describe('Assistant', () => {
  beforeEach(() => mockApi());

  it('is voice only: a microphone, no text input, and all languages selectable', async () => {
    const { container } = open('/assistant');
    expect(await screen.findByRole('button', { name: 'Start speaking' })).toBeTruthy();
    expect(container.querySelector('textarea, input[type="text"]')).toBeNull();
    const speak = screen.getByLabelText('I speak');
    await waitFor(() => expect(within(speak).getAllByRole('option')).toHaveLength(12)); // auto + 11
    expect(screen.getByLabelText('Reply in')).toBeTruthy();
    expect(screen.getByRole('radio', { name: 'Assistant' }).getAttribute('aria-checked')).toBe('true');
  });

  it('shows the reply and opens the result in the artifact panel', async () => {
    mockApi({ '/api/agent/turn': () => REPLY, '/api/voice/speak': () => ({ audio: 'AAAA', mime_type: 'audio/wav' }) });
    open('/assistant');
    fireEvent.click(await screen.findByText('How much sugar is left?'));
    expect(await screen.findByText('100 kilos of rice left.')).toBeTruthy();
    const body = JSON.parse(calls.find((c) => c.path === '/api/agent/turn').options.body);
    expect(body).toMatchObject({ text: 'How much sugar is left?', mode: 'assistant', input_language: 'auto', reply_language: 'same' });
    expect(screen.getByRole('button', { name: /Rice stock/ })).toBeTruthy();
    expect(screen.getByRole('complementary', { name: 'Result' }).textContent).toContain('100');
  });

  it('records, sends audio with the chosen languages, and plays the spoken reply', async () => {
    mockApi({ '/api/agent/voice-turn': () => ({ ...REPLY, transcript: 'ಸಕ್ಕರೆ ಎಷ್ಟಿದೆ', detected_language: 'kn-IN', audio: 'AAAA', audio_mime: 'audio/wav' }) });
    const stopTrack = vi.fn();
    Object.defineProperty(navigator, 'mediaDevices', { configurable: true, value: { getUserMedia: vi.fn(async () => ({ getTracks: () => [{ stop: stopTrack }] })) } });
    globalThis.MediaRecorder = class {
      static isTypeSupported() { return true; }
      constructor() { this.state = 'inactive'; this.mimeType = 'audio/webm'; }
      start() { this.state = 'recording'; this.ondataavailable?.({ data: new Blob(['x']) }); }
      stop() { this.state = 'inactive'; this.onstop?.(); }
    };
    open('/assistant');
    fireEvent.change(await screen.findByLabelText('I speak'), { target: { value: 'kn-IN' } });
    fireEvent.change(screen.getByLabelText('Reply in'), { target: { value: 'hi-IN' } });

    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Start speaking' })); });
    expect(await screen.findByText('Listening. Tap to send.')).toBeTruthy();
    expect(screen.getByText('0:00 / 5:00')).toBeTruthy();
    await act(async () => { fireEvent.click(screen.getByRole('button', { name: 'Stop and send' })); });

    expect(await screen.findByText('100 kilos of rice left.')).toBeTruthy();
    expect(screen.getByText('ಸಕ್ಕರೆ ಎಷ್ಟಿದೆ')).toBeTruthy();
    const form = calls.find((c) => c.path === '/api/agent/voice-turn').options.body;
    expect(form.get('input_language')).toBe('kn-IN');
    expect(form.get('reply_language')).toBe('hi-IN');
    expect(form.get('mode')).toBe('assistant');
    expect(form.get('audio')).toBeInstanceOf(Blob);
    expect(stopTrack).toHaveBeenCalled(); // microphone released
    await waitFor(() => expect(screen.getByText('Tap to speak')).toBeTruthy());
  });

  it('dictation mode sends mode=dictation and shows an error plainly when the server fails', async () => {
    mockApi({ '/api/agent/turn': () => ({ __status: 502, error: { message: 'The language model is unreachable.' } }) });
    open('/assistant');
    fireEvent.click(await screen.findByRole('radio', { name: 'Dictation' }));
    expect(JSON.parse(localStorage.getItem('vyapari.settings.v1')).mode).toBe('dictation');
    fireEvent.click(screen.getByText('Who owes me money?'));
    expect((await screen.findByRole('alert')).textContent).toBe('The language model is unreachable.');
    expect(screen.getByText('Tap to speak')).toBeTruthy(); // back to idle, ready to retry
  });
});

describe('Dashboard and apps', () => {
  beforeEach(() => mockApi());

  it('shows today as a ledger with rupee formatting and attention lists', async () => {
    mockApi({ '/api/dashboard/seed': () => ({ seeded: true, products: 8, customers: 3 }) });
    open('/dashboard');
    const ledger = within(await screen.findByLabelText("Today's figures"));
    expect(ledger.getByText('₹300.00')).toBeTruthy();                // sales
    expect(ledger.getByText('₹40.00')).toBeTruthy();                 // profit on goods
    expect(ledger.getByText('-₹10.00')).toBeTruthy();                // 40 - 50 left in hand
    expect(ledger.getByText(/₹200.00 more than yesterday/)).toBeTruthy();
    expect(await screen.findByText(/2 kg left/)).toBeTruthy();       // low stock
    expect(screen.getByText('Ramesh')).toBeTruthy();                 // money to collect
    for (const name of ['Today', 'Stock', 'Sales', 'Credit (udhaar)', 'Expenses']) expect(screen.getByRole('link', { name })).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Load demo data' }));
    expect(await screen.findByText('Loaded 8 demo items & 3 customers.')).toBeTruthy();
  });

  it('warns when Google sign-in is not configured and disables Connect', async () => {
    open('/integrations');
    expect(await screen.findByText(/Google sign-in is not set up/)).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Connect Gmail' }).disabled).toBe(true);
  });

  it('lets the user save Google OAuth Client ID and Secret online to enable Connect', async () => {
    let configured = false;
    mockApi({
      '/api/connectors': () => [
        { slug: 'gmail', name: 'Gmail', description: 'Email yourself reports.', icon: 'mail', configured, connected: false, account: null, config: {}, configurable: ['allowed_recipients'], tools: [{ slug: 'GMAIL_SEND_EMAIL', description: 'Send an email.', read_only: false }] },
      ],
      '/api/connectors/oauth/config': (opts) => {
        if (opts.method === 'PUT') {
          configured = true;
          return { provider: 'google', configured: true, source: 'db', client_id: 'cid-online', has_client_secret: true, client_secret_preview: 'secr********9999', redirect_uri: 'http://localhost:5000/api/connectors/oauth/callback' };
        }
        return { provider: 'google', configured, source: configured ? 'db' : 'none', client_id: configured ? 'cid-online' : '', has_client_secret: configured, client_secret_preview: configured ? 'secr********9999' : '', redirect_uri: 'http://localhost:5000/api/connectors/oauth/callback' };
      },
    });

    open('/integrations');
    expect(await screen.findByRole('button', { name: 'Connect Gmail' })).toBeTruthy();
    expect(screen.getByRole('button', { name: 'Connect Gmail' }).disabled).toBe(true);
    expect(screen.queryByRole('button', { name: 'Sign in with Google' })).toBeNull();

    fireEvent.change(screen.getByLabelText('Google Client ID'), { target: { value: 'cid-online' } });
    fireEvent.change(screen.getByLabelText('Google Client Secret'), { target: { value: 'secret-9999' } });
    fireEvent.click(screen.getByRole('button', { name: 'Save Google credentials' }));

    expect(await screen.findByText(/Google OAuth credentials saved/)).toBeTruthy();
    await waitFor(() => expect(screen.getByRole('button', { name: 'Connect Gmail' }).disabled).toBe(false));
  });

  it('has a dedicated LLM section with per-provider model selection, masked keys, and history', async () => {
    const providers = [
      { id: 'groq', name: 'Groq', is_known: true, free_tier: true, requires_api_key: true, default_base_url: '', default_model: 'groq/llama-3.3-70b-versatile', suggested_models: ['groq/llama-3.3-70b-versatile', 'groq/openai/gpt-oss-120b'], hint: 'Free tier' },
      { id: 'openai_compatible', name: 'Custom OpenAI-compatible', is_known: false, free_tier: false, requires_api_key: false, default_base_url: 'http://localhost:20128/v1', default_model: 'auto', suggested_models: ['auto'], hint: 'Custom' },
    ];
    let state = {
      active: { source: 'omniroute', provider: 'omniroute', effective_model: 'auto', api_key_preview: '', configured: true },
      keys: [],
      history: [],
    };
    mockApi({
      '/api/llm/providers': () => providers,
      '/api/llm/keys': (opts) => {
        if (opts.method === 'POST') {
          const sent = JSON.parse(opts.body);
          state = {
            active: { source: 'ui', active_key_id: 'k1', provider: sent.provider, effective_model: sent.model, api_key_preview: 'gsk_********9999', configured: true },
            keys: [{ id: 'k1', provider: sent.provider, provider_name: 'Groq', effective_model: sent.model, api_key_masked: 'gsk_********9999', is_active: true, created_at: '2026-11-30 18:40:00', last_used_at: '2026-11-30 18:40:00' }],
            history: [{ id: 1, key_id: 'k1', event: 'added', provider: sent.provider, provider_name: 'Groq', model: sent.model, api_key_masked: 'gsk_********9999', detail: '', created_at: '2026-11-30 18:40:00' }],
          };
        }
        return state;
      },
      '/api/llm/keys/k1': (opts) => {
        if (opts.method === 'DELETE') {
          state = {
            active: { source: 'omniroute', provider: 'omniroute', effective_model: 'auto', api_key_preview: '', configured: true },
            keys: [],
            history: [
              { id: 2, key_id: 'k1', event: 'deleted', provider: 'groq', provider_name: 'Groq', model: 'groq/openai/gpt-oss-120b', api_key_masked: 'gsk_********9999', detail: '', created_at: '2026-11-30 18:41:00' },
              ...state.history,
            ],
          };
        }
        return state;
      },
    });

    open('/llm');
    expect(await screen.findByLabelText('Provider')).toBeTruthy();
    expect(screen.getByText(/Stored in local SQLite — API keys are encrypted at rest/)).toBeTruthy();
    expect(screen.getByText(/Encrypted in local SQLite/)).toBeTruthy();
    // Known provider shows Model select dropdown and hides Base URL
    expect(screen.getByLabelText('Model').tagName).toBe('SELECT');
    expect(screen.queryByLabelText(/Base URL/)).toBeNull();
    expect(screen.getByLabelText(/API key/, { selector: 'input' }).getAttribute('type')).toBe('password');

    // Switching to Custom shows free-text Model name and Base URL inputs
    fireEvent.change(screen.getByLabelText('Provider'), { target: { value: 'openai_compatible' } });
    expect(screen.getByLabelText('Model name')).toBeTruthy();
    expect(screen.getByLabelText(/Base URL/)).toBeTruthy();

    // Switch back to Groq, select a Groq model from dropdown, enter API key, and add
    fireEvent.change(screen.getByLabelText('Provider'), { target: { value: 'groq' } });
    fireEvent.change(screen.getByLabelText('Model'), { target: { value: 'groq/openai/gpt-oss-120b' } });
    fireEvent.change(screen.getByLabelText(/API key/, { selector: 'input' }), { target: { value: 'gsk_secret_9999' } });
    fireEvent.click(screen.getByRole('button', { name: /Add & Activate/ }));

    expect(await screen.findByText(/Added and activated groq\/openai\/gpt-oss-120b/)).toBeTruthy();
    expect(screen.getAllByText('gsk_********9999').length).toBeGreaterThanOrEqual(2);
    expect(screen.getByText('Added')).toBeTruthy();

    fireEvent.click(screen.getByRole('button', { name: 'Delete Groq key' }));
    expect(await screen.findByText('API key removed from database.')).toBeTruthy();
    expect(screen.getByText('Deleted')).toBeTruthy();
  });
});

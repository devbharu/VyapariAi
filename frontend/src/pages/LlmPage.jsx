import { Check, Cpu, History, KeyRound, LoaderCircle, Lock, Play, Trash2 } from 'lucide-react';
import { useCallback, useEffect, useMemo, useState } from 'react';
import { api } from '../api/client';
import PageHead from '../components/ui/PageHead';

const CUSTOM_MODEL_OPTION = '__custom__';

const EVENT_LABELS = {
  added: 'Added',
  activated: 'Activated',
  tested: 'Tested OK',
  test_failed: 'Test failed',
  deleted: 'Deleted',
};

export default function LlmPage() {
  const [providers, setProviders] = useState([]);
  const [state, setState] = useState({ active: null, keys: [], history: [] });
  const [provider, setProvider] = useState('');
  const [selectedModel, setSelectedModel] = useState('');
  const [customModel, setCustomModel] = useState('');
  const [customBaseUrl, setCustomBaseUrl] = useState('');
  const [apiKey, setApiKey] = useState('');
  const [loading, setLoading] = useState(true);
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const [notice, setNotice] = useState(null);

  const applyProviderDefaults = useCallback((p, activeModel = '') => {
    if (!p) return;
    if (p.is_known) {
      const models = p.suggested_models || [];
      if (activeModel && models.includes(activeModel)) {
        setSelectedModel(activeModel);
        setCustomModel('');
      } else if (activeModel && activeModel !== p.default_model) {
        setSelectedModel(CUSTOM_MODEL_OPTION);
        setCustomModel(activeModel);
      } else {
        setSelectedModel(p.default_model || models[0] || '');
        setCustomModel('');
      }
      setCustomBaseUrl('');
    } else {
      setSelectedModel('');
      setCustomModel(activeModel || p.default_model || '');
      setCustomBaseUrl(p.default_base_url || '');
    }
  }, []);

  const load = useCallback(async () => {
    try {
      const [providerList, llmState] = await Promise.all([
        api.get('/llm/providers'),
        api.get('/llm/keys'),
      ]);
      setProviders(providerList);
      setState(llmState);
      setProvider((current) => {
        const chosenId = (current && providerList.some((p) => p.id === current))
          ? current
          : (llmState.active?.provider && providerList.some((p) => p.id === llmState.active.provider)
            ? llmState.active.provider
            : providerList[0]?.id || '');
        const chosen = providerList.find((p) => p.id === chosenId);
        if (!current && chosen) {
          const activeModel = llmState.active?.provider === chosen.id ? llmState.active?.effective_model : '';
          applyProviderDefaults(chosen, activeModel);
        }
        return chosenId;
      });
      setError(null);
    } catch (e) {
      setError(e.message);
    } finally {
      setLoading(false);
    }
  }, [applyProviderDefaults]);

  useEffect(() => { load(); }, [load]);

  const preset = useMemo(
    () => providers.find((p) => p.id === provider) || null,
    [providers, provider],
  );
  const isKnown = Boolean(preset?.is_known);
  const knownModels = useMemo(() => preset?.suggested_models || [], [preset]);
  const usingCustomKnownModel = isKnown && selectedModel === CUSTOM_MODEL_OPTION;

  const effectiveChosenModel = isKnown
    ? (usingCustomKnownModel ? customModel.trim() : selectedModel.trim())
    : customModel.trim();

  const onProviderChange = (nextId) => {
    setProvider(nextId);
    setApiKey('');
    setNotice(null);
    const next = providers.find((p) => p.id === nextId);
    applyProviderDefaults(next);
  };

  const buildPayload = () => {
    if (isKnown) {
      return {
        provider,
        model: effectiveChosenModel,
        api_key: apiKey.trim(),
      };
    }
    return {
      provider,
      model: customModel.trim(),
      base_url: customBaseUrl.trim(),
      api_key: apiKey.trim(),
    };
  };

  const onAdd = async (event) => {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const nextState = await api.post('/llm/keys', buildPayload());
      setState(nextState);
      setApiKey('');
      setNotice({
        good: true,
        text: `Added and activated ${nextState.active?.effective_model || preset?.name}.`,
      });
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const onTestInput = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.post('/llm/test', buildPayload());
      setNotice({ good: true, text: `Connected to ${res.model} (replied: "${res.reply}").` });
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const onActivate = async (keyId) => {
    setBusy(true);
    setNotice(null);
    try {
      const nextState = await api.post(`/llm/keys/${keyId}/activate`, {});
      setState(nextState);
      setNotice({ good: true, text: `Switched active model to ${nextState.active?.effective_model}.` });
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const onTestSaved = async (keyId) => {
    setBusy(true);
    setNotice(null);
    try {
      const res = await api.post(`/llm/keys/${keyId}/test`, {});
      await load();
      setNotice({ good: true, text: `Verified ${res.model} (replied: "${res.reply}").` });
    } catch (e) {
      await load();
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const onDelete = async (keyId) => {
    setBusy(true);
    setNotice(null);
    try {
      const nextState = await api.delete(`/llm/keys/${keyId}`);
      setState(nextState);
      setNotice({ good: true, text: 'API key removed from database.' });
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const canSubmit = Boolean(
    provider &&
    effectiveChosenModel &&
    (!isKnown || !preset?.requires_api_key || apiKey.trim()),
  );

  return (
    <div className="llm-page">
      <PageHead title="LLM">
        Select a provider, choose its model, and add your API key. Known providers set their endpoint automatically.
      </PageHead>

      <p className="llm-caption">
        <Lock size={14} aria-hidden="true" />
        Stored in local SQLite — API keys are encrypted at rest.
      </p>

      {loading && <p className="loading" aria-busy="true">Loading LLM configuration.</p>}
      {error && <p className="notice notice--bad" role="alert">{error}</p>}

      {!loading && !error && (
        <>
          <section className="llm-panel" aria-labelledby="llm-add-heading">
            <div className="llm-panel__head">
              <span className="llm-panel__icon" aria-hidden="true"><Cpu size={22} /></span>
              <div>
                <h3 id="llm-add-heading">Add API key</h3>
                {state.active && (
                  <p className={`llm-active ${state.active.configured ? 'llm-active--on' : ''}`}>
                    <Check size={16} aria-hidden="true" />
                    Active: {state.active.effective_model || 'not configured'}
                    {state.active.api_key_preview ? ` · ${state.active.api_key_preview}` : ''}
                    {` (${state.active.source === 'ui' ? 'saved in DB' : state.active.source})`}
                  </p>
                )}
              </div>
            </div>

            <form className="llm-form" onSubmit={onAdd}>
              <div className="llm-select-grid">
                <div className="llm-field">
                  <label htmlFor="llm-provider">Provider</label>
                  <select
                    id="llm-provider"
                    className="field"
                    value={provider}
                    onChange={(e) => onProviderChange(e.target.value)}
                  >
                    {providers.map((p) => (
                      <option key={p.id} value={p.id}>
                        {p.name}{p.free_tier ? ' (Free tier)' : ''}
                      </option>
                    ))}
                  </select>
                </div>

                {isKnown && (
                  <div className="llm-field">
                    <label htmlFor="llm-model-select">Model</label>
                    <select
                      id="llm-model-select"
                      className="field"
                      value={selectedModel}
                      onChange={(e) => {
                        setSelectedModel(e.target.value);
                        if (e.target.value !== CUSTOM_MODEL_OPTION) setCustomModel('');
                      }}
                    >
                      {knownModels.map((m) => (
                        <option key={m} value={m}>{m}</option>
                      ))}
                      <option value={CUSTOM_MODEL_OPTION}>Other model...</option>
                    </select>
                  </div>
                )}
              </div>

              {usingCustomKnownModel && (
                <div className="llm-field">
                  <label htmlFor="llm-custom-known-model">Custom model for {preset?.name}</label>
                  <input
                    id="llm-custom-known-model"
                    className="field"
                    type="text"
                    placeholder={`e.g. ${preset?.default_model || 'provider/model-name'}`}
                    value={customModel}
                    onChange={(e) => setCustomModel(e.target.value)}
                    required
                  />
                </div>
              )}

              {!isKnown && (
                <div className="llm-custom-grid">
                  <div className="llm-field">
                    <label htmlFor="llm-model">Model name</label>
                    <input
                      id="llm-model"
                      className="field"
                      type="text"
                      placeholder="e.g. deepseek/deepseek-chat"
                      value={customModel}
                      onChange={(e) => setCustomModel(e.target.value)}
                      required
                    />
                  </div>
                  <div className="llm-field">
                    <label htmlFor="llm-base-url">Base URL (optional)</label>
                    <input
                      id="llm-base-url"
                      className="field"
                      type="url"
                      placeholder="https://api.example.com/v1"
                      value={customBaseUrl}
                      onChange={(e) => setCustomBaseUrl(e.target.value)}
                    />
                  </div>
                </div>
              )}

              {isKnown && preset?.default_base_url && (
                <p className="llm-auto-note">
                  Endpoint configured automatically: <strong>{preset.default_base_url}</strong>
                </p>
              )}

              <div className="llm-field">
                <label htmlFor="llm-api-key">
                  <KeyRound size={15} aria-hidden="true" />
                  API key {preset?.requires_api_key ? '' : '(optional)'}
                </label>
                <input
                  id="llm-api-key"
                  className="field"
                  type="password"
                  autoComplete="new-password"
                  placeholder={preset?.requires_api_key ? 'Paste API key (stored encrypted)' : 'Optional for local models'}
                  value={apiKey}
                  onChange={(e) => setApiKey(e.target.value)}
                  required={Boolean(preset?.requires_api_key)}
                />
                {preset?.hint && <span className="llm-hint">{preset.hint}</span>}
              </div>

              <div className="llm-actions">
                <button type="submit" className="btn" disabled={busy || !canSubmit}>
                  {busy ? <LoaderCircle size={16} className="spin" aria-hidden="true" /> : null}
                  Add &amp; Activate
                </button>
                <button type="button" className="btn btn--quiet" disabled={busy || !canSubmit} onClick={onTestInput}>
                  Test key
                </button>
              </div>

              {notice && (
                <p className={`notice ${notice.good ? 'notice--good' : 'notice--bad'}`} role="status">
                  {notice.text}
                </p>
              )}
            </form>
          </section>

          <section className="llm-section" aria-labelledby="llm-keys-heading">
            <div className="llm-section__head">
              <h3 id="llm-keys-heading">Added API keys</h3>
              <span className="llm-badge-lock">
                <Lock size={14} aria-hidden="true" /> Encrypted in local SQLite
              </span>
            </div>

            {state.keys.length === 0 ? (
              <p className="llm-empty">No API keys added in the database yet.</p>
            ) : (
              <ul className="llm-list">
                {state.keys.map((item) => (
                  <li key={item.id} className={`llm-item ${item.is_active ? 'llm-item--active' : ''}`}>
                    <div className="llm-item__info">
                      <div className="llm-item__title">
                        <strong>{item.provider_name}</strong>
                        {item.is_active && <span className="llm-pill llm-pill--active">Active</span>}
                      </div>
                      <p className="llm-item__meta">
                        <span>{item.effective_model}</span>
                        <span>·</span>
                        <code className="llm-secret">{item.api_key_masked || '********'}</code>
                      </p>
                      <p className="llm-item__time">
                        Added {item.created_at}
                        {item.last_used_at ? ` · Last used ${item.last_used_at}` : ''}
                      </p>
                    </div>
                    <div className="llm-item__actions">
                      <button
                        type="button"
                        className="btn btn--quiet"
                        disabled={busy}
                        onClick={() => onTestSaved(item.id)}
                      >
                        <Play size={14} aria-hidden="true" /> Test
                      </button>
                      {!item.is_active && (
                        <button
                          type="button"
                          className="btn btn--quiet"
                          disabled={busy}
                          onClick={() => onActivate(item.id)}
                        >
                          Use
                        </button>
                      )}
                      <button
                        type="button"
                        className="btn btn--danger"
                        disabled={busy}
                        onClick={() => onDelete(item.id)}
                        aria-label={`Delete ${item.provider_name} key`}
                      >
                        <Trash2 size={15} aria-hidden="true" /> Delete
                      </button>
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className="llm-section" aria-labelledby="llm-history-heading">
            <div className="llm-section__head">
              <h3 id="llm-history-heading">
                <History size={18} aria-hidden="true" /> API key history
              </h3>
            </div>

            {state.history.length === 0 ? (
              <p className="llm-empty">No key activity recorded yet.</p>
            ) : (
              <ul className="llm-history">
                {state.history.map((entry) => (
                  <li key={entry.id} className="llm-history__row">
                    <span className={`llm-event llm-event--${entry.event}`}>
                      {EVENT_LABELS[entry.event] || entry.event}
                    </span>
                    <span className="llm-history__main">
                      <strong>{entry.provider_name}</strong> ({entry.model})
                      {entry.api_key_masked ? <> · <code className="llm-secret">{entry.api_key_masked}</code></> : null}
                      {entry.detail ? <span className="llm-history__detail"> — {entry.detail}</span> : null}
                    </span>
                    <span className="llm-history__time">{entry.created_at}</span>
                  </li>
                ))}
              </ul>
            )}
          </section>
        </>
      )}
    </div>
  );
}

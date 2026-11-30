import { Check, FileSpreadsheet, KeyRound, Lock, Mail, Plug, Plus, RotateCcw, Trash2, Unplug } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import PageHead from '../components/ui/PageHead';
import { useConnectors } from '../context/ConnectorsContext';

const ICONS = { mail: Mail, sheet: FileSpreadsheet };

function GoogleOAuthSetup({ toolkits }) {
  const { oauthConfig, saveOAuthConfig, clearOAuthConfig } = useConnectors();
  const [clientId, setClientId] = useState('');
  const [clientSecret, setClientSecret] = useState('');
  const [busy, setBusy] = useState(false);
  const [notice, setNotice] = useState(null);

  useEffect(() => {
    if (oauthConfig?.client_id) setClientId(oauthConfig.client_id);
  }, [oauthConfig?.client_id]);

  const googleConfigured = Boolean(oauthConfig?.configured) || toolkits.some((t) => t.configured);

  const onSave = async (event) => {
    event.preventDefault();
    setBusy(true);
    setNotice(null);
    try {
      const saved = await saveOAuthConfig(clientId.trim(), clientSecret.trim());
      setClientSecret('');
      setNotice({ good: true, text: 'Google OAuth credentials saved. You can connect Gmail or Sheets below.' });
      if (saved?.client_id) setClientId(saved.client_id);
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const onClear = async () => {
    setBusy(true);
    setNotice(null);
    try {
      const next = await clearOAuthConfig();
      setClientId(next?.client_id || '');
      setClientSecret('');
      setNotice({ good: true, text: 'Cleared saved Google OAuth credentials.' });
    } catch (e) {
      setNotice({ good: false, text: e.message });
    } finally {
      setBusy(false);
    }
  };

  const redirectUri = oauthConfig?.redirect_uri || 'http://localhost:5000/api/connectors/oauth/callback';

  return (
    <section className="oauth-card" aria-labelledby="google-oauth-heading">
      <div className="oauth-card__head">
        <span className="app__icon" aria-hidden="true"><KeyRound size={22} /></span>
        <div>
          <h3 id="google-oauth-heading" className="app__name">Google OAuth setup</h3>
          <p className="app__desc">
            {googleConfigured
              ? 'Google OAuth Client ID and Secret are configured. You can connect Gmail and Google Sheets below.'
              : 'Paste your Google Cloud OAuth Client ID and Secret here to enable Connect Gmail and Google Sheets without editing .env.'}
          </p>
          <p className="oauth-caption">
            <Lock size={13} aria-hidden="true" />
            Stored encrypted in local SQLite · Authorized redirect URI: <code>{redirectUri}</code>
          </p>
        </div>
      </div>

      <form className="oauth-form" onSubmit={onSave}>
        <div className="oauth-grid">
          <div className="oauth-field">
            <label htmlFor="google-client-id">Google Client ID</label>
            <input
              id="google-client-id"
              className="field"
              type="text"
              placeholder="1234567890-abc.apps.googleusercontent.com"
              value={clientId}
              onChange={(e) => setClientId(e.target.value)}
              required
            />
          </div>
          <div className="oauth-field">
            <label htmlFor="google-client-secret">Google Client Secret</label>
            <input
              id="google-client-secret"
              className="field"
              type="password"
              autoComplete="new-password"
              placeholder={
                oauthConfig?.has_client_secret
                  ? `Saved (${oauthConfig.client_secret_preview}) — leave blank to keep`
                  : 'Paste Google Client Secret'
              }
              value={clientSecret}
              onChange={(e) => setClientSecret(e.target.value)}
              required={!oauthConfig?.has_client_secret}
            />
          </div>
        </div>

        <div className="oauth-actions">
          <button type="submit" className="btn" disabled={busy || !clientId.trim()}>
            {busy ? 'Saving...' : 'Save Google credentials'}
          </button>
          {oauthConfig?.source === 'db' && (
            <button type="button" className="btn btn--danger" disabled={busy} onClick={onClear}>
              <RotateCcw size={15} aria-hidden="true" /> Reset to .env
            </button>
          )}
        </div>

        {notice && (
          <p className={`notice ${notice.good ? 'notice--good' : 'notice--bad'}`} role="status">
            {notice.text}
          </p>
        )}
      </form>
    </section>
  );
}

function Recipients({ app }) {
  const { saveRecipients } = useConnectors();
  const [draft, setDraft] = useState('');
  const [error, setError] = useState(null);
  const list = app.config.allowed_recipients || [];

  const persist = async (next) => {
    try {
      setError(null);
      await saveRecipients(app.slug, next);
    } catch (e) {
      setError(e.message);
    }
  };
  const add = async (event) => {
    event.preventDefault();
    if (!draft.trim()) return;
    await persist([...list, draft.trim()]);
    setDraft('');
  };

  return (
    <div className="app__extra">
      <p className="extra-title">Addresses the assistant may email</p>
      <p className="extra-hint">Your own address ({app.account}) is always allowed. Nothing can be sent anywhere else.</p>
      {list.length > 0 && (
        <ul className="recipients">
          {list.map((r) => (
            <li key={r}>
              <span>{r}</span>
              <button type="button" onClick={() => persist(list.filter((x) => x !== r))} aria-label={`Remove ${r}`}>
                <Trash2 size={16} aria-hidden="true" /> Remove
              </button>
            </li>
          ))}
        </ul>
      )}
      <form className="add-recipient" onSubmit={add}>
        <label className="visually-hidden" htmlFor="recipient">Email address to allow</label>
        <input id="recipient" className="field" type="email" placeholder="accountant@example.com" value={draft} onChange={(e) => setDraft(e.target.value)} />
        <button type="submit" className="btn btn--quiet"><Plus size={18} aria-hidden="true" />Allow address</button>
      </form>
      {error && <p className="notice notice--bad" role="alert">{error}</p>}
    </div>
  );
}

function AppRow({ app }) {
  const { connect, disconnect } = useConnectors();
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState(null);
  const Icon = ICONS[app.icon] || Plug;

  const run = async (action) => {
    setBusy(true);
    setError(null);
    try {
      await action(app.slug);
    } catch (e) {
      setError(e.message);
      setBusy(false);
    }
  };

  return (
    <li className="app">
      <span className="app__icon"><Icon size={22} aria-hidden="true" /></span>
      <div>
        <h3 className="app__name">{app.name}</h3>
        <p className="app__desc">{app.description}</p>
        <p className={`app__status ${app.connected ? 'app__status--on' : ''}`}>
          {app.connected ? <Check size={16} aria-hidden="true" /> : <Unplug size={16} aria-hidden="true" />}
          {app.connected ? `Connected as ${app.account || 'your account'}` : 'Not connected'}
        </p>
        <ul className="app__tools">
          {app.tools.map((t) => <li key={t.slug}>{t.description.split('.')[0]}</li>)}
        </ul>
        {error && <p className="notice notice--bad" role="alert">{error}</p>}
      </div>
      <div className="app__action">
        {app.connected ? (
          <button type="button" className="btn btn--danger" disabled={busy} onClick={() => run(disconnect)}>Disconnect</button>
        ) : (
          <button type="button" className="btn" disabled={busy || !app.configured} onClick={() => run(connect)}>Connect {app.name}</button>
        )}
      </div>
      {app.connected && app.configurable.includes('allowed_recipients') && <Recipients app={app} />}
    </li>
  );
}

export default function IntegrationsPage() {
  const { toolkits, loading, error, reload } = useConnectors();
  const [params, setParams] = useSearchParams();
  const [banner, setBanner] = useState(null);

  useEffect(() => {
    const connected = params.get('connected');
    const failed = params.get('error');
    if (!connected && !failed) return;
    setBanner(connected ? { good: true, text: 'Connected. You can now ask the assistant to use it.' } : { good: false, text: `Could not connect: ${failed}` });
    setParams({}, { replace: true });
    reload();
  }, [params, setParams, reload]);

  const unconfigured = toolkits.length > 0 && toolkits.every((t) => !t.configured);

  return (
    <div className="integrations">
      <PageHead title="Connected apps">
        Let the assistant email you reports and keep a Google Sheet up to date. You stay in control of what it can reach.
      </PageHead>
      {banner && <p className={`notice ${banner.good ? 'notice--good' : 'notice--bad'}`} role="status">{banner.text}</p>}
      {unconfigured && (
        <p className="notice notice--bad">
          Google sign-in is not set up yet. Paste your Google Client ID and Client Secret below (or add them to backend/.env).
        </p>
      )}
      <GoogleOAuthSetup toolkits={toolkits} />
      {loading && <p className="loading" aria-busy="true">Loading apps.</p>}
      {error && <p className="notice notice--bad" role="alert">{error}</p>}
      <ul className="apps">
        {toolkits.map((app) => <AppRow key={app.slug} app={app} />)}
      </ul>
    </div>
  );
}

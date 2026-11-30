import { Check, FileSpreadsheet, Mail, Plug, Plus, Trash2, Unplug } from 'lucide-react';
import { useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import PageHead from '../components/ui/PageHead';
import { useConnectors } from '../context/ConnectorsContext';

const ICONS = { mail: Mail, sheet: FileSpreadsheet };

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
          Google sign-in is not set up on the server. Add GOOGLE_CLIENT_ID and GOOGLE_CLIENT_SECRET to backend/.env, then restart it.
        </p>
      )}
      {loading && <p className="loading" aria-busy="true">Loading apps.</p>}
      {error && <p className="notice notice--bad" role="alert">{error}</p>}
      <ul className="apps">
        {toolkits.map((app) => <AppRow key={app.slug} app={app} />)}
      </ul>
    </div>
  );
}

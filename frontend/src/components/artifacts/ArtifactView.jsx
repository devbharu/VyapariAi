import { ArrowRight, Check, ExternalLink, Plug, TriangleAlert } from 'lucide-react';
import { Link } from 'react-router-dom';
import { formatCell, money, prettyHeader, quantity } from '../../lib/format';
import BarList from '../charts/BarList';
import DataTable from './DataTable';
import { artifactMeta } from './artifactMeta';

function Metric({ a }) {
  return (
    <p className="metric">
      <span className="metric__value">{formatCell(a.value, a.label)}</span>
      <span className="metric__label">{prettyHeader(a.label)}</span>
    </p>
  );
}

const WHAT = { stock: 'Stock', balance: 'Owes you' };

function Changes({ a }) {
  return (
    <ul className="changes">
      {a.items.map((c, i) => {
        const fmt = (v) => (c.what === 'balance' ? money(v) : `${quantity(v)}${c.unit ? ` ${c.unit}` : ''}`);
        return (
          <li key={i} className="changes__row">
            <span className="changes__item">{c.item}</span>
            {c.what === 'added' ? (
              <span className="changes__delta">Added to your shop</span>
            ) : (
              <span className="changes__delta">
                <span className="changes__what">{WHAT[c.what] || c.what}</span>
                <span className="num">{fmt(c.before)}</span>
                <ArrowRight size={16} aria-label="changed to" />
                <strong className="num">{fmt(c.after)}</strong>
              </span>
            )}
          </li>
        );
      })}
    </ul>
  );
}

function Action({ a }) {
  const Status = a.status === 'done' ? Check : a.status === 'failed' ? TriangleAlert : Plug;
  return (
    <div className={`action action--${a.status}`}>
      <p className="action__line"><Status size={20} aria-hidden="true" />{a.detail}</p>
      {a.status === 'needs_connection' && (
        <Link className="btn" to="/integrations">Connect {a.app}</Link>
      )}
      {a.url && (
        <a className="btn btn--quiet" href={a.url} target="_blank" rel="noreferrer noopener">
          Open in Google <ExternalLink size={16} aria-hidden="true" />
        </a>
      )}
    </div>
  );
}

export default function ArtifactView({ artifact: a }) {
  const { title } = artifactMeta(a);
  return (
    <article className="artifact">
      <h2 className="artifact__title">{title}</h2>
      {a.type === 'metric' && <Metric a={a} />}
      {a.type === 'table' && <DataTable columns={a.columns} rows={a.rows} truncated={a.truncated} />}
      {a.type === 'bar' && <BarList labels={a.labels} values={a.values} series={a.series} />}
      {a.type === 'changes' && <Changes a={a} />}
      {a.type === 'action' && <Action a={a} />}
    </article>
  );
}

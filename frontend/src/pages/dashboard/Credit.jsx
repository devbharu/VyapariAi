import Async from '../../components/ui/Async';
import EmptyState from '../../components/ui/EmptyState';
import PageHead from '../../components/ui/PageHead';
import { useDashboardResource } from '../../context/DashboardContext';
import { money, sqlTimeLabel } from '../../lib/format';

export default function Credit() {
  const state = useDashboardResource('credit');
  return (
    <>
      <PageHead title="Credit (udhaar)">What each customer owes you. Say "Ramesh paid 200 rupees" to settle part of it.</PageHead>
      <Async state={state}>
        {(rows) => rows.length === 0 ? (
          <EmptyState title="No customers yet" action={{ to: '/assistant', label: 'Open the assistant' }}>
            Customers are added the first time you sell to them on credit.
          </EmptyState>
        ) : (
          <div className="table-scroll" role="region" aria-label="Customer balances" tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr><th scope="col">Customer</th><th scope="col">Phone</th><th scope="col">Last entry</th><th scope="col" className="num">Owes you</th></tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>{r.name}</td>
                    <td>{r.phone || ''}</td>
                    <td>{r.last_activity ? sqlTimeLabel(r.last_activity) : 'No entries'}</td>
                    <td className={`num ${r.balance > 0 ? 'owed' : ''}`}>{money(r.balance)}</td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        )}
      </Async>
    </>
  );
}

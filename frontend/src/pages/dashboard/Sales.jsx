import Async from '../../components/ui/Async';
import EmptyState from '../../components/ui/EmptyState';
import PageHead from '../../components/ui/PageHead';
import { useDashboardResource } from '../../context/DashboardContext';
import { money, sqlTimeLabel } from '../../lib/format';

const MODE = { cash: 'Cash', upi: 'UPI', credit: 'On credit' };

export default function Sales() {
  const state = useDashboardResource('sales?limit=50');
  return (
    <>
      <PageHead title="Sales">Your latest bills, newest first.</PageHead>
      <Async state={state}>
        {(rows) => rows.length === 0 ? (
          <EmptyState title="No sales recorded yet" action={{ to: '/assistant', label: 'Record a sale by voice' }}>
            Tap the microphone and say what you sold, for example "5 kg rice at 60 rupees".
          </EmptyState>
        ) : (
          <div className="table-scroll" role="region" aria-label="Sales list" tabIndex={0}>
            <table className="data-table">
              <thead>
                <tr><th scope="col">When</th><th scope="col">Customer</th><th scope="col">Items</th><th scope="col">Paid by</th><th scope="col" className="num">Total</th></tr>
              </thead>
              <tbody>
                {rows.map((r) => (
                  <tr key={r.id}>
                    <td>{sqlTimeLabel(r.sold_at)}</td>
                    <td>{r.customer || 'Walk-in'}</td>
                    <td>{r.items}</td>
                    <td>{MODE[r.payment_mode] || r.payment_mode}</td>
                    <td className="num">{money(r.total)}</td>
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

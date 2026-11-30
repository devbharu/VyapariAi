import BarList from '../../components/charts/BarList';
import Async from '../../components/ui/Async';
import EmptyState from '../../components/ui/EmptyState';
import PageHead from '../../components/ui/PageHead';
import { useDashboardResource } from '../../context/DashboardContext';
import { money, sqlTimeLabel } from '../../lib/format';

export default function Expenses() {
  const state = useDashboardResource('expenses');
  return (
    <>
      <PageHead title="Expenses">Money you spent running the shop.</PageHead>
      <Async state={state}>
        {({ recent, by_category: byCategory }) => recent.length === 0 ? (
          <EmptyState title="No expenses recorded" action={{ to: '/assistant', label: 'Record an expense by voice' }}>
            Say for example "paid 500 rupees for electricity".
          </EmptyState>
        ) : (
          <>
            <section className="block" style={{ marginBottom: 40, maxWidth: 640 }}>
              <h3>This month by category</h3>
              <BarList labels={byCategory.map((c) => c.category)} values={byCategory.map((c) => c.total)} series="total" />
            </section>
            <div className="table-scroll" role="region" aria-label="Recent expenses" tabIndex={0}>
              <table className="data-table">
                <thead>
                  <tr><th scope="col">When</th><th scope="col">Category</th><th scope="col">Note</th><th scope="col" className="num">Amount</th></tr>
                </thead>
                <tbody>
                  {recent.map((r) => (
                    <tr key={r.id}><td>{sqlTimeLabel(r.spent_at)}</td><td>{r.category}</td><td>{r.note || ''}</td><td className="num">{money(r.amount)}</td></tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        )}
      </Async>
    </>
  );
}

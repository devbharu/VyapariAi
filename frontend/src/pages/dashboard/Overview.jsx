import { ArrowDownRight, ArrowUpRight, TriangleAlert } from 'lucide-react';
import BarList from '../../components/charts/BarList';
import TrendChart from '../../components/charts/TrendChart';
import Async from '../../components/ui/Async';
import PageHead from '../../components/ui/PageHead';
import { useDashboardResource } from '../../context/DashboardContext';
import { money, quantity } from '../../lib/format';

function SalesDelta({ today, yesterday }) {
  if (!yesterday) return <span className="ledger__note">No sales yesterday to compare with</span>;
  const diff = today - yesterday;
  const up = diff >= 0;
  const Icon = up ? ArrowUpRight : ArrowDownRight;
  return (
    <span className={`ledger__note delta ${up ? 'delta--up' : 'delta--down'}`}>
      <Icon size={14} aria-hidden="true" />
      {money(Math.abs(diff))} {up ? 'more' : 'less'} than yesterday
    </span>
  );
}

export default function Overview() {
  const summary = useDashboardResource('summary');
  const trend = useDashboardResource('trend?days=7');
  const top = useDashboardResource('top-products');
  const low = useDashboardResource('low-stock');
  const credit = useDashboardResource('credit');
  const today = new Date().toLocaleDateString('en-IN', { weekday: 'long', day: 'numeric', month: 'long' });

  return (
    <>
      <PageHead title="Today">{today}</PageHead>
      <Async state={summary}>
        {(s) => {
          const net = s.gross_profit_today - s.expenses_today;
          return (
            <section className="ledger" aria-label="Today's figures">
              <div className="ledger__row ledger__row--lead">
                <span className="ledger__name">
                  Sales
                  <SalesDelta today={s.sales_today} yesterday={s.sales_yesterday} />
                </span>
                <span className="ledger__figure">{money(s.sales_today)}</span>
              </div>
              <div className="ledger__row">
                <span className="ledger__name">Profit on goods sold<span className="ledger__note">{s.bills_today} {s.bills_today === 1 ? 'bill' : 'bills'} today</span></span>
                <span className="ledger__figure">{money(s.gross_profit_today)}</span>
              </div>
              <div className="ledger__row">
                <span className="ledger__name">Expenses</span>
                <span className="ledger__figure">{money(s.expenses_today)}</span>
              </div>
              <div className="ledger__row ledger__row--total">
                <span className="ledger__name">Left in hand<span className="ledger__note">Profit minus expenses</span></span>
                <span className={`ledger__figure ${net < 0 ? 'ledger__figure--loss' : ''}`}>{money(net)}</span>
              </div>
            </section>
          );
        }}
      </Async>

      <div className="cols">
        <section className="block">
          <h3>Last 7 days</h3>
          <Async state={trend}>{(d) => <TrendChart data={d} />}</Async>
        </section>
        <section className="block">
          <h3>Best sellers this month</h3>
          <Async state={top}>
            {(rows) => rows.length
              ? <BarList labels={rows.map((r) => `${r.name} (${quantity(r.qty)} ${r.unit})`)} values={rows.map((r) => r.revenue)} series="revenue" />
              : <p className="loading">Nothing sold yet.</p>}
          </Async>
        </section>
      </div>

      <div className="cols">
        <section className="block">
          <h3>Running low</h3>
          <Async state={low}>
            {(rows) => rows.length ? (
              <ul className="plain-list">
                {rows.map((r) => (
                  <li key={r.id}>
                    <span>{r.name}<span className="sub"> reorder at {quantity(r.reorder_level)} {r.unit}</span></span>
                    <span className="low"><TriangleAlert size={16} aria-hidden="true" />{quantity(r.stock_qty)} {r.unit} left</span>
                  </li>
                ))}
              </ul>
            ) : <p className="loading">Every item is above its reorder level.</p>}
          </Async>
        </section>
        <section className="block">
          <h3>Money to collect</h3>
          <Async state={credit}>
            {(rows) => {
              const owing = rows.filter((r) => r.balance > 0).slice(0, 5);
              return owing.length ? (
                <ul className="plain-list">
                  {owing.map((r) => (
                    <li key={r.id}><span>{r.name}</span><span className="owed num">{money(r.balance)}</span></li>
                  ))}
                </ul>
              ) : <p className="loading">Nobody owes you anything.</p>;
            }}
          </Async>
        </section>
      </div>
    </>
  );
}

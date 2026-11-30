import { TriangleAlert } from 'lucide-react';
import { useMemo, useState } from 'react';
import Async from '../../components/ui/Async';
import EmptyState from '../../components/ui/EmptyState';
import PageHead from '../../components/ui/PageHead';
import { useDashboardResource } from '../../context/DashboardContext';
import { money, quantity } from '../../lib/format';

export default function Inventory() {
  const state = useDashboardResource('inventory');
  const [query, setQuery] = useState('');
  const rows = useMemo(() => {
    const q = query.trim().toLowerCase();
    return (state.data || []).filter((r) => !q || `${r.name} ${r.aliases}`.toLowerCase().includes(q));
  }, [state.data, query]);

  return (
    <>
      <PageHead title="Stock">Items below their reorder level are listed first.</PageHead>
      <Async state={state}>
        {(all) => all.length === 0 ? (
          <EmptyState title="No items yet" action={{ to: '/assistant', label: 'Open the assistant' }}>
            Say the name, unit and price of an item to add it, for example "add jaggery, sold per kilo at 70 rupees".
          </EmptyState>
        ) : (
          <>
            <div className="toolbar">
              <label className="visually-hidden" htmlFor="stock-search">Search items</label>
              <input id="stock-search" className="field" type="search" placeholder="Search by name or local name" value={query} onChange={(e) => setQuery(e.target.value)} />
            </div>
            <div className="table-scroll" role="region" aria-label="Stock list" tabIndex={0}>
              <table className="data-table">
                <thead>
                  <tr><th scope="col">Item</th><th scope="col" className="num">In stock</th><th scope="col" className="num">Reorder at</th><th scope="col" className="num">Price</th></tr>
                </thead>
                <tbody>
                  {rows.map((r) => (
                    <tr key={r.id}>
                      <td>{r.name}<span className="aliases">{r.aliases}</span></td>
                      <td className="num">
                        {r.low ? <span className="low"><TriangleAlert size={16} aria-hidden="true" />{quantity(r.stock_qty)} {r.unit}</span> : `${quantity(r.stock_qty)} ${r.unit}`}
                      </td>
                      <td className="num">{quantity(r.reorder_level)} {r.unit}</td>
                      <td className="num">{r.sell_price == null ? '' : `${money(r.sell_price)} per ${r.unit}`}</td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
            {rows.length === 0 && <p className="loading">No item matches "{query}".</p>}
          </>
        )}
      </Async>
    </>
  );
}

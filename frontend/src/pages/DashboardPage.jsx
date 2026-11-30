import { Database, HandCoins, LayoutDashboard, Package, Receipt, Trash2, Wallet } from 'lucide-react';
import { useState } from 'react';
import { NavLink, Outlet } from 'react-router-dom';
import { useDashboard } from '../context/DashboardContext';

const SECTIONS = [
  { to: 'overview', label: 'Today', Icon: LayoutDashboard },
  { to: 'inventory', label: 'Stock', Icon: Package },
  { to: 'sales', label: 'Sales', Icon: Receipt },
  { to: 'credit', label: 'Credit (udhaar)', Icon: HandCoins },
  { to: 'expenses', label: 'Expenses', Icon: Wallet },
];

export default function DashboardPage() {
  const { seedDemo, clearDb } = useDashboard();
  const [busy, setBusy] = useState(false);
  const [status, setStatus] = useState(null);

  const onSeed = async () => {
    setBusy(true);
    setStatus(null);
    try {
      const res = await seedDemo();
      setStatus(
        res.seeded
          ? `Loaded ${res.products} demo items & ${res.customers} customers.`
          : `Shop already has ${res.products} items.`,
      );
    } catch (e) {
      setStatus(e.message);
    } finally {
      setBusy(false);
    }
  };

  const onClear = async () => {
    setBusy(true);
    setStatus(null);
    try {
      await clearDb();
      setStatus('Cleared shop database.');
    } catch (e) {
      setStatus(e.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="dash">
      <aside className="dash__side">
        <h1 className="dash__title">My shop</h1>
        <nav className="dash__nav" aria-label="Shop sections">
          {SECTIONS.map(({ to, label, Icon }) => (
            <NavLink key={to} to={to} className="dash__link">
              <Icon size={20} aria-hidden="true" />
              {label}
            </NavLink>
          ))}
        </nav>
        <div className="dash__demo">
          <button type="button" className="btn btn--quiet dash__demo-btn" disabled={busy} onClick={onSeed}>
            <Database size={16} aria-hidden="true" />
            {busy ? 'Working...' : 'Load demo data'}
          </button>
          <button type="button" className="btn btn--danger dash__demo-btn" disabled={busy} onClick={onClear}>
            <Trash2 size={16} aria-hidden="true" />
            Clear DB
          </button>
          {status && <p className="dash__demo-note" role="status">{status}</p>}
        </div>
      </aside>
      <div className="dash__content">
        <Outlet />
      </div>
    </div>
  );
}

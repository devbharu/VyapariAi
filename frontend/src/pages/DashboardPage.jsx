import { HandCoins, LayoutDashboard, Package, Receipt, Wallet } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';

const SECTIONS = [
  { to: 'overview', label: 'Today', Icon: LayoutDashboard },
  { to: 'inventory', label: 'Stock', Icon: Package },
  { to: 'sales', label: 'Sales', Icon: Receipt },
  { to: 'credit', label: 'Credit (udhaar)', Icon: HandCoins },
  { to: 'expenses', label: 'Expenses', Icon: Wallet },
];

export default function DashboardPage() {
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
      </aside>
      <div className="dash__content">
        <Outlet />
      </div>
    </div>
  );
}

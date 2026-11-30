import { Cpu, LayoutDashboard, Mic, Plug } from 'lucide-react';
import { NavLink, Outlet } from 'react-router-dom';

const LINKS = [
  { to: '/assistant', label: 'Assistant', Icon: Mic },
  { to: '/dashboard', label: 'My shop', Icon: LayoutDashboard },
  { to: '/llm', label: 'LLM', Icon: Cpu },
  { to: '/integrations', label: 'Apps', Icon: Plug },
];

export default function AppShell() {
  return (
    <div className="shell">
      <nav className="rail" aria-label="Main">
        <p className="rail__brand">Vyapari<br />AI</p>
        {LINKS.map(({ to, label, Icon }) => (
          <NavLink key={to} to={to} className="rail__link">
            <Icon size={24} aria-hidden="true" />
            {label}
          </NavLink>
        ))}
      </nav>
      <main className="shell__main">
        <Outlet />
      </main>
    </div>
  );
}

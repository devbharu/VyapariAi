import { Link } from 'react-router-dom';

export default function EmptyState({ title, children, action }) {
  return (
    <div className="empty">
      <h3>{title}</h3>
      <p>{children}</p>
      {action && <Link className="btn" to={action.to}>{action.label}</Link>}
    </div>
  );
}

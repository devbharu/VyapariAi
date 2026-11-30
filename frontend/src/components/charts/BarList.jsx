import { formatCell } from '../../lib/format';

/** Horizontal bars: labels stay readable at any width, which suits long Indic item names. */
export default function BarList({ labels, values, series = '' }) {
  const max = Math.max(...values, 1);
  return (
    <ul className="bars">
      {labels.map((label, i) => (
        <li key={label + i} className="bars__row">
          <span className="bars__label">{label}</span>
          <span className="bars__track" aria-hidden="true">
            <span className="bars__fill" style={{ width: `${Math.max(2, (values[i] / max) * 100)}%` }} />
          </span>
          <span className="bars__value num">{formatCell(values[i], series)}</span>
        </li>
      ))}
    </ul>
  );
}

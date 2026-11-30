import { dayLabel, money } from '../../lib/format';

const W = 640, H = 220, PAD = { top: 16, right: 8, bottom: 28, left: 8 };

/** Seven-day sales (blue) beside expenses (red). Hand-drawn SVG: no chart library needed. */
export default function TrendChart({ data }) {
  const max = Math.max(...data.flatMap((d) => [d.sales, d.expenses]), 1);
  const slot = (W - PAD.left - PAD.right) / data.length;
  const barW = Math.min(26, slot * 0.34);
  const y = (v) => H - PAD.bottom - (v / max) * (H - PAD.top - PAD.bottom);
  const label = `Sales and expenses for the last ${data.length} days. ` + data.map((d) => `${dayLabel(d.date)}: sales ${money(d.sales)}, expenses ${money(d.expenses)}`).join('. ');

  return (
    <>
      <svg className="trend" viewBox={`0 0 ${W} ${H}`} role="img" aria-label={label}>
        <line x1={PAD.left} x2={W - PAD.right} y1={H - PAD.bottom} y2={H - PAD.bottom} stroke="var(--ink)" strokeWidth="2" />
        <text x={PAD.left} y={PAD.top - 4}>{money(max)}</text>
        {data.map((d, i) => {
          const cx = PAD.left + slot * i + slot / 2;
          const today = i === data.length - 1;
          return (
            <g key={d.date}>
              <rect x={cx - barW - 1} y={y(d.sales)} width={barW} height={H - PAD.bottom - y(d.sales)} fill={today ? 'var(--ink)' : 'var(--blue)'} />
              <rect x={cx + 1} y={y(d.expenses)} width={barW} height={H - PAD.bottom - y(d.expenses)} fill="var(--red)" opacity="0.8" />
              <text x={cx} y={H - 8} textAnchor="middle" style={today ? { fill: 'var(--ink)', fontWeight: 700 } : undefined}>{today ? 'Today' : dayLabel(d.date)}</text>
            </g>
          );
        })}
      </svg>
      <p className="trend__legend">
        <span><span className="swatch" style={{ background: 'var(--blue)' }} />Sales</span>
        <span><span className="swatch" style={{ background: 'var(--red)', opacity: 0.8 }} />Expenses</span>
      </p>
    </>
  );
}

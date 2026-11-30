import { formatCell, isNumeric, prettyHeader } from '../../lib/format';

export default function DataTable({ columns, rows, truncated }) {
  const numeric = columns.map((_, i) => rows.some((r) => isNumeric(r[i])));
  return (
    <>
      <div className="table-scroll" role="region" aria-label="Results table" tabIndex={0}>
        <table className="data-table">
          <thead>
            <tr>
              {columns.map((c, i) => (
                <th key={c} scope="col" className={numeric[i] ? 'num' : undefined}>{prettyHeader(c)}</th>
              ))}
            </tr>
          </thead>
          <tbody>
            {rows.map((row, r) => (
              <tr key={r}>
                {row.map((cell, i) => (
                  <td key={i} className={numeric[i] ? 'num' : undefined}>{formatCell(cell, columns[i])}</td>
                ))}
              </tr>
            ))}
          </tbody>
        </table>
      </div>
      {truncated && <p className="table-note">Only the first rows are shown. Ask a narrower question to see the rest.</p>}
    </>
  );
}

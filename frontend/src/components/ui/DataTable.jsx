export function DataTable({ columns, rows = [], emptyContent = null, keyField = 'id' }) {
  return (
    <div className="overflow-x-auto rounded-md border border-ocean-700">
      <table className="w-full min-w-[640px] border-collapse text-left text-xs">
        <thead>
          <tr className="border-b border-ocean-700 bg-ocean-900/90 text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
            {columns.map((col) => (
              <th
                key={col.key}
                className={`px-3.5 py-2.5 whitespace-nowrap ${col.align === 'right' ? 'text-right' : 'text-left'}`}
              >
                {col.label}
              </th>
            ))}
          </tr>
        </thead>
        <tbody className="divide-y divide-ocean-700/70 bg-ocean-850">
          {rows.length === 0 ? (
            <tr>
              <td colSpan={columns.length} className="p-4">
                {emptyContent}
              </td>
            </tr>
          ) : (
            rows.map((row, idx) => (
              <tr
                key={row[keyField] ?? idx}
                className="transition-colors hover:bg-ocean-800/70"
              >
                {columns.map((col) => (
                  <td
                    key={col.key}
                    className={`px-3.5 py-2.5 text-ice-200 ${col.align === 'right' ? 'text-right tabular-nums' : ''} ${col.mono ? 'font-mono text-[11px]' : ''}`}
                  >
                    {col.render ? col.render(row) : row[col.key] ?? '—'}
                  </td>
                ))}
              </tr>
            ))
          )}
        </tbody>
      </table>
    </div>
  );
}

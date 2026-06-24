export function DataTable({ columns, rows, emptyMessage }) {
  if (!rows.length) {
    return <div className="empty-state">{emptyMessage}</div>;
  }

  return (
    <div className="overflow-auto rounded border border-slate-200">
      <table className="min-w-full border-collapse bg-white text-sm">
        <thead>
          <tr className="bg-slate-50">
            {columns.map((column) => (
              <th key={column.header} className="border-b border-slate-200 px-4 py-3 text-left text-xs font-bold uppercase text-slate-600">
                {column.header}
              </th>
            ))}
          </tr>
        </thead>
        <tbody>
          {rows.map((row, rowIndex) => (
            <tr key={row.id || row.user_id || row.router_id || row.audit_log_id || rowIndex}>
              {columns.map((column) => (
                <td key={column.header} className="border-b border-slate-100 px-4 py-3 align-top">
                  {column.render(row)}
                </td>
              ))}
            </tr>
          ))}
        </tbody>
      </table>
    </div>
  );
}

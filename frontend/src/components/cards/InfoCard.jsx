export function InfoCard({ title, action, children }) {
  return (
    <section className="card">
      {(title || action) && <div className="mb-4 flex items-center justify-between gap-3">
        <h2 className="text-base font-bold text-slate-950">{title}</h2>
        {action}
      </div>}
      {children}
    </section>
  );
}

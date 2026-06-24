const toneMap = {
  active: "bg-green-50 text-green-700",
  disabled: "bg-red-50 text-red-700",
  reachable: "bg-green-50 text-green-700",
  failed: "bg-red-50 text-red-700",
  warning: "bg-amber-50 text-amber-700",
  low: "bg-green-50 text-green-700",
  medium: "bg-amber-50 text-amber-700",
  high: "bg-rose-50 text-rose-700",
  critical: "bg-red-50 text-red-700",
  neutral: "bg-slate-100 text-slate-700"
};

export function StatusBadge({ label, tone = "neutral" }) {
  return (
    <span className={`inline-flex min-h-6 items-center rounded-full px-2.5 text-xs font-semibold ${toneMap[tone] || toneMap.neutral}`}>
      {label}
    </span>
  );
}

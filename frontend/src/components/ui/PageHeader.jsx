import { Badge } from './Badge.jsx';

export function PageHeader({ title, description, category, statusBadge, actions }) {
  return (
    <div className="flex flex-col gap-3 border-b border-ocean-700/80 pb-4 sm:flex-row sm:items-end sm:justify-between">
      <div className="min-w-0">
        <div className="flex flex-wrap items-center gap-2">
          {category ? (
            <span className="font-mono text-[11px] font-medium tracking-wider text-cyan-400 uppercase">
              {category}
            </span>
          ) : null}
          {statusBadge ? statusBadge : null}
        </div>
        <h1 className="mt-1 text-xl font-semibold tracking-tight text-ice-100 sm:text-2xl">
          {title}
        </h1>
        {description ? (
          <p className="mt-1 max-w-3xl text-xs leading-relaxed text-ice-300 sm:text-sm">
            {description}
          </p>
        ) : null}
      </div>
      {actions ? <div className="flex flex-wrap items-center gap-2 shrink-0">{actions}</div> : null}
    </div>
  );
}

export function StatCard({
  label,
  value = '—',
  unit,
  sublabel,
  icon: Icon,
  status = 'pending-config',
  accent = 'cyan',
  onClick,
}) {
  const accentClasses = {
    cyan: 'text-cyan-400 border-cyan-500/25 bg-cyan-500/10',
    teal: 'text-teal-400 border-teal-500/25 bg-teal-500/10',
    amber: 'text-amber-300 border-amber-500/25 bg-amber-500/10',
    slate: 'text-ice-300 border-ocean-600 bg-ocean-800',
  };

  const badgeVariant =
    status === 'connected' || status === 'ready'
      ? 'teal'
      : status === 'local-only'
        ? 'cyan'
        : 'amber';

  const badgeText =
    status === 'connected'
      ? 'Live'
      : status === 'ready'
        ? 'UI Ready'
        : status === 'local-only'
          ? 'Local'
          : 'Awaiting API';

  const content = (
    <div className="flex h-full flex-col justify-between gap-3">
      <div className="flex items-start justify-between gap-2">
        <span className="text-xs font-medium text-ice-300">{label}</span>
        {Icon ? (
          <div
            className={`flex h-7 w-7 shrink-0 items-center justify-center rounded-md border ${accentClasses[accent] || accentClasses.cyan}`}
          >
            <Icon className="h-3.5 w-3.5" aria-hidden="true" />
          </div>
        ) : null}
      </div>
      <div className="flex items-baseline gap-1.5">
        <span className="font-mono text-2xl font-semibold tracking-tight text-ice-100 tabular-nums">
          {value}
        </span>
        {unit ? <span className="text-xs text-ice-400">{unit}</span> : null}
      </div>
      <div className="flex items-center justify-between gap-2 border-t border-ocean-700/70 pt-2.5">
        <span className="truncate text-[11px] text-ice-400">{sublabel}</span>
        <Badge variant={badgeVariant} size="sm">
          {badgeText}
        </Badge>
      </div>
    </div>
  );

  if (onClick) {
    return (
      <button
        type="button"
        onClick={onClick}
        className="w-full rounded-lg border border-ocean-700 bg-ocean-850 p-4 text-left transition-colors hover:border-cyan-500/40 hover:bg-ocean-800/80 focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/70"
      >
        {content}
      </button>
    );
  }

  return (
    <div className="rounded-lg border border-ocean-700 bg-ocean-850 p-4">
      {content}
    </div>
  );
}

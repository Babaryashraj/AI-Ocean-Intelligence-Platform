import { Inbox } from 'lucide-react';

export function EmptyState({
  icon: Icon = Inbox,
  title = 'No records available',
  description = 'Connect the verified FastAPI endpoint to populate real observations and assessments.',
  action = null,
  compact = false,
}) {
  return (
    <div
      className={`flex flex-col items-center justify-center rounded-md border border-dashed border-ocean-600 bg-ocean-900/50 text-center ${
        compact ? 'px-4 py-6' : 'px-6 py-12'
      }`}
    >
      <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-ocean-700 bg-ocean-850 text-ice-300">
        <Icon className="h-5 w-5" aria-hidden="true" />
      </div>
      <p className="mt-3 text-sm font-medium text-ice-100">{title}</p>
      <p className="mt-1 max-w-md text-xs leading-relaxed text-ice-300">{description}</p>
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

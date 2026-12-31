import { Loader2 } from 'lucide-react';

export function LoadingState({
  title = 'Loading module data',
  description = 'Requesting records from the configured FastAPI service.',
  compact = false,
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex flex-col items-center justify-center rounded-md border border-dashed border-ocean-600 bg-ocean-900/60 text-center ${
        compact ? 'px-4 py-6' : 'px-6 py-12'
      }`}
    >
      <Loader2 className="h-5 w-5 animate-spin text-cyan-400" aria-hidden="true" />
      <p className="mt-3 text-sm font-medium text-ice-100">{title}</p>
      {description ? <p className="mt-1 max-w-md text-xs text-ice-300">{description}</p> : null}
    </div>
  );
}

import { AlertTriangle, RotateCw } from 'lucide-react';
import { Button } from './Button.jsx';

export function ErrorState({
  title = 'Unable to retrieve data',
  message = 'An unexpected error occurred while contacting the API service.',
  code,
  status,
  onRetry,
  compact = false,
}) {
  return (
    <div
      role="alert"
      className={`flex flex-col items-center justify-center rounded-md border border-red-500/30 bg-red-500/6 text-center ${
        compact ? 'px-4 py-6' : 'px-6 py-10'
      }`}
    >
      <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-red-500/30 bg-red-500/12 text-red-300">
        <AlertTriangle className="h-5 w-5" aria-hidden="true" />
      </div>
      <p className="mt-3 text-sm font-medium text-ice-100">{title}</p>
      <p className="mt-1 max-w-lg text-xs leading-relaxed text-ice-300">{message}</p>
      {code || status ? (
        <div className="mt-2 flex flex-wrap items-center justify-center gap-1.5">
          {status ? (
            <span className="rounded bg-ocean-900 px-2 py-0.5 font-mono text-[11px] text-red-300">
              HTTP {status}
            </span>
          ) : null}
          {code ? (
            <span className="rounded bg-ocean-900 px-2 py-0.5 font-mono text-[11px] text-red-300">
              {code}
            </span>
          ) : null}
        </div>
      ) : null}
      {onRetry ? (
        <div className="mt-4">
          <Button variant="secondary" size="sm" icon={RotateCw} onClick={onRetry}>
            Retry Request
          </Button>
        </div>
      ) : null}
    </div>
  );
}

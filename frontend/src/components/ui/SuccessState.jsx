import { CheckCircle2 } from 'lucide-react';

export function SuccessState({
  title = 'Response received',
  description = 'Data was returned by the configured FastAPI endpoint.',
  metaLabel = null,
  action = null,
  compact = false,
}) {
  return (
    <div
      role="status"
      aria-live="polite"
      className={`flex flex-col items-center justify-center rounded-md border border-teal-500/30 bg-teal-500/6 text-center ${
        compact ? 'px-4 py-6' : 'px-6 py-10'
      }`}
    >
      <div className="flex h-10 w-10 items-center justify-center rounded-lg border border-teal-500/30 bg-teal-500/12 text-teal-400">
        <CheckCircle2 className="h-5 w-5" aria-hidden="true" />
      </div>
      <p className="mt-3 text-sm font-medium text-ice-100">{title}</p>
      {description ? (
        <p className="mt-1 max-w-lg text-xs leading-relaxed text-ice-300">{description}</p>
      ) : null}
      {metaLabel ? (
        <span className="mt-2 rounded bg-ocean-900 px-2 py-0.5 font-mono text-[11px] text-teal-300">
          {metaLabel}
        </span>
      ) : null}
      {action ? <div className="mt-4">{action}</div> : null}
    </div>
  );
}

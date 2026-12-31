const STATUS_CONFIG = {
  connected: {
    dot: 'bg-teal-400',
    text: 'text-teal-400',
    label: 'Connected',
  },
  ready: {
    dot: 'bg-teal-400',
    text: 'text-teal-400',
    label: 'UI Ready',
  },
  'local-only': {
    dot: 'bg-cyan-400',
    text: 'text-cyan-400',
    label: 'Local Only',
  },
  'pending-config': {
    dot: 'bg-amber-400',
    text: 'text-amber-300',
    label: 'Pending API',
  },
  loading: {
    dot: 'bg-cyan-400 animate-pulse',
    text: 'text-cyan-300',
    label: 'Checking',
  },
  error: {
    dot: 'bg-red-400',
    text: 'text-red-300',
    label: 'Error',
  },
  offline: {
    dot: 'bg-slate-500',
    text: 'text-ice-400',
    label: 'Offline',
  },
};

export function StatusIndicator({ status = 'pending-config', label, showDot = true, className = '' }) {
  const cfg = STATUS_CONFIG[status] || STATUS_CONFIG['pending-config'];
  return (
    <span className={`inline-flex items-center gap-1.5 text-xs font-medium whitespace-nowrap ${cfg.text} ${className}`}>
      {showDot ? <span className={`h-2 w-2 rounded-full ${cfg.dot}`} aria-hidden="true" /> : null}
      <span>{label || cfg.label}</span>
    </span>
  );
}

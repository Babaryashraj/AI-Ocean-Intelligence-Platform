const VARIANT_CLASSES = {
  neutral: 'bg-ocean-800 text-ice-200 border-ocean-600',
  cyan: 'bg-cyan-500/12 text-cyan-400 border-cyan-500/30',
  teal: 'bg-teal-500/12 text-teal-400 border-teal-500/30',
  amber: 'bg-amber-500/12 text-amber-300 border-amber-500/30',
  red: 'bg-red-500/12 text-red-300 border-red-500/30',
};

const SIZE_CLASSES = {
  sm: 'px-2 py-0.5 text-[11px]',
  md: 'px-2.5 py-1 text-xs',
};

export function Badge({
  children,
  variant = 'neutral',
  size = 'sm',
  className = '',
}) {
  return (
    <span
      className={`inline-flex items-center gap-1.5 rounded-md border font-medium whitespace-nowrap ${VARIANT_CLASSES[variant] || VARIANT_CLASSES.neutral} ${SIZE_CLASSES[size] || SIZE_CLASSES.sm} ${className}`}
    >
      {children}
    </span>
  );
}

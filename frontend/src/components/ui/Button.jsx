const VARIANT_CLASSES = {
  primary:
    'bg-cyan-500 text-ocean-950 hover:bg-cyan-400 border-cyan-400/50 font-semibold',
  secondary:
    'bg-ocean-800 text-ice-100 hover:bg-ocean-700 border-ocean-600 font-medium',
  ghost:
    'bg-transparent text-ice-300 hover:bg-ocean-800 hover:text-ice-100 border-transparent font-medium',
  outline:
    'bg-transparent text-cyan-400 hover:bg-cyan-500/10 border-cyan-500/40 font-medium',
  danger:
    'bg-red-500/15 text-red-300 hover:bg-red-500/25 border-red-500/35 font-medium',
};

const SIZE_CLASSES = {
  sm: 'px-2.5 py-1.5 text-xs rounded-md',
  md: 'px-3.5 py-2 text-sm rounded-md',
  lg: 'px-4 py-2.5 text-sm rounded-lg',
};

export function Button({
  children,
  type = 'button',
  variant = 'secondary',
  size = 'md',
  icon: Icon,
  disabled = false,
  className = '',
  ...props
}) {
  return (
    <button
      type={type}
      disabled={disabled}
      className={`inline-flex items-center justify-center gap-2 border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/70 disabled:cursor-not-allowed disabled:opacity-50 ${VARIANT_CLASSES[variant] || VARIANT_CLASSES.secondary} ${SIZE_CLASSES[size] || SIZE_CLASSES.md} ${className}`}
      {...props}
    >
      {Icon ? <Icon className="h-4 w-4 shrink-0" aria-hidden="true" /> : null}
      {children}
    </button>
  );
}

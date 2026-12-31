export function Toggle({ checked, onChange, label, description, disabled = false }) {
  return (
    <label
      className={`flex items-start justify-between gap-4 ${disabled ? 'cursor-not-allowed opacity-60' : 'cursor-pointer'}`}
    >
      <div className="min-w-0">
        {label ? <span className="block text-sm font-medium text-ice-100">{label}</span> : null}
        {description ? (
          <span className="mt-0.5 block text-xs leading-relaxed text-ice-300">{description}</span>
        ) : null}
      </div>
      <button
        type="button"
        role="switch"
        aria-checked={checked}
        disabled={disabled}
        onClick={() => !disabled && onChange(!checked)}
        className={`relative mt-0.5 inline-flex h-5 w-9 shrink-0 items-center rounded-full border transition-colors focus:outline-none focus-visible:ring-2 focus-visible:ring-cyan-400/70 ${
          checked
            ? 'border-cyan-400/60 bg-cyan-500/30'
            : 'border-ocean-600 bg-ocean-900'
        }`}
      >
        <span
          className={`inline-block h-3.5 w-3.5 rounded-full transition-transform ${
            checked ? 'translate-x-[18px] bg-cyan-300' : 'translate-x-[3px] bg-ice-400'
          }`}
        />
      </button>
    </label>
  );
}

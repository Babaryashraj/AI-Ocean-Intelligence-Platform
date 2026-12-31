export function Select({
  label,
  hint,
  options = [],
  className = '',
  id,
  ...props
}) {
  return (
    <div className="space-y-1.5">
      {label ? (
        <label htmlFor={id} className="block text-xs font-medium text-ice-200">
          {label}
        </label>
      ) : null}
      <select
        id={id}
        className={`w-full rounded-md border border-ocean-600 bg-ocean-900 px-3 py-2 text-sm text-ice-100 transition-colors focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400/50 disabled:cursor-not-allowed disabled:opacity-60 ${className}`}
        {...props}
      >
        {options.map((opt) => (
          <option key={opt.value} value={opt.value} className="bg-ocean-900 text-ice-100">
            {opt.label}
          </option>
        ))}
      </select>
      {hint ? <p className="text-[11px] text-ice-400">{hint}</p> : null}
    </div>
  );
}

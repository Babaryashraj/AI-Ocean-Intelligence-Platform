export function Tabs({ items = [], activeId, onChange, className = '' }) {
  return (
    <div
      role="tablist"
      className={`inline-flex flex-wrap items-center gap-1 rounded-md border border-ocean-700 bg-ocean-900 p-1 ${className}`}
    >
      {items.map((item) => {
        const isActive = item.id === activeId;
        return (
          <button
            key={item.id}
            type="button"
            role="tab"
            aria-selected={isActive}
            onClick={() => onChange(item.id)}
            className={`rounded px-2.5 py-1 text-xs font-medium transition-colors ${
              isActive
                ? 'bg-cyan-500/18 text-cyan-300 border border-cyan-500/35'
                : 'border border-transparent text-ice-300 hover:bg-ocean-800 hover:text-ice-100'
            }`}
          >
            {item.label}
          </button>
        );
      })}
    </div>
  );
}

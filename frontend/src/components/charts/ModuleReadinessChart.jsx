import {
  Bar,
  BarChart,
  CartesianGrid,
  Legend,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Layers } from 'lucide-react';
import { MODULE_CATEGORIES, PLATFORM_MODULES } from '../../config/modules.js';
import { Badge } from '../ui/Badge.jsx';
import { ChartCard } from './ChartCard.jsx';

function buildReadinessByCategory() {
  const shortLabels = {
    [MODULE_CATEGORIES.CORE]: 'Core',
    [MODULE_CATEGORIES.POLLUTION]: 'Pollution',
    [MODULE_CATEGORIES.ECOSYSTEMS]: 'Ecosystems',
    [MODULE_CATEGORIES.MARITIME]: 'Maritime',
    [MODULE_CATEGORIES.ATMOSPHERE]: 'Weather',
    [MODULE_CATEGORIES.INTELLIGENCE]: 'Intelligence',
    [MODULE_CATEGORIES.RECORDS]: 'Records',
  };

  return Object.values(MODULE_CATEGORIES).map((category) => {
    const items = PLATFORM_MODULES.filter((m) => m.category === category);
    const connectedApi = items.filter((m) => m.apiStatus === 'connected').length;
    const pendingApi = items.filter((m) => m.apiStatus === 'pending-config').length;
    const localOnly = items.filter((m) => m.apiStatus === 'local-only').length;
    return {
      category: shortLabels[category] || category,
      fullCategory: category,
      uiReady: items.length,
      connectedApi,
      pendingApi,
      localOnly,
    };
  });
}

function CustomTooltip({ active, payload }) {
  if (!active || !payload?.length) return null;
  const row = payload[0].payload;
  return (
    <div className="rounded-md border border-ocean-600 bg-ocean-900 px-3 py-2 text-xs shadow-lg">
      <div className="font-semibold text-ice-100">{row.fullCategory}</div>
      <div className="mt-1.5 space-y-1">
        <div className="flex items-center justify-between gap-4 text-teal-400">
          <span>Frontend Routes Built</span>
          <span className="font-mono tabular-nums">{row.uiReady}</span>
        </div>
        <div className="flex items-center justify-between gap-4 text-cyan-300">
          <span>FastAPI Routes Wired</span>
          <span className="font-mono tabular-nums">{row.connectedApi}</span>
        </div>
        <div className="flex items-center justify-between gap-4 text-amber-300">
          <span>Pending Model / Config</span>
          <span className="font-mono tabular-nums">{row.pendingApi}</span>
        </div>
        {row.localOnly > 0 ? (
          <div className="flex items-center justify-between gap-4 text-cyan-400">
            <span>Local-only Views</span>
            <span className="font-mono tabular-nums">{row.localOnly}</span>
          </div>
        ) : null}
      </div>
    </div>
  );
}

export function ModuleReadinessChart() {
  const data = buildReadinessByCategory();

  return (
    <ChartCard
      title="Module Integration Coverage"
      subtitle="Actual frontend route count vs. FastAPI endpoint configuration state by domain"
      icon={Layers}
      action={<Badge variant="teal">Verified Registry</Badge>}
      footer="Derived directly from src/config/modules.js — reflects real frontend wiring status."
    >
      <ResponsiveContainer width="100%" height="100%">
        <BarChart data={data} margin={{ top: 8, right: 12, left: -16, bottom: 4 }} barGap={4}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1b3152" vertical={false} />
          <XAxis
            dataKey="category"
            tick={{ fill: '#94aec9', fontSize: 11 }}
            axisLine={{ stroke: '#1b3152' }}
            tickLine={false}
          />
          <YAxis
            allowDecimals={false}
            tick={{ fill: '#6b88a8', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          <Tooltip content={<CustomTooltip />} cursor={{ fill: 'rgba(34, 211, 238, 0.06)' }} />
          <Legend
            wrapperStyle={{ fontSize: 11, color: '#94aec9', paddingTop: 6 }}
            iconType="square"
          />
          <Bar
            dataKey="uiReady"
            name="Frontend Ready"
            fill="#2dd4bf"
            radius={[3, 3, 0, 0]}
            maxBarSize={26}
          />
          <Bar
            dataKey="connectedApi"
            name="FastAPI Wired"
            fill="#22d3ee"
            radius={[3, 3, 0, 0]}
            maxBarSize={26}
          />
          <Bar
            dataKey="pendingApi"
            name="Pending Model/Config"
            fill="#f59e0b"
            radius={[3, 3, 0, 0]}
            maxBarSize={26}
          />
        </BarChart>
      </ResponsiveContainer>
    </ChartCard>
  );
}

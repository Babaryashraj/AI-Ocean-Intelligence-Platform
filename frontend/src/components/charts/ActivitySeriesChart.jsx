import { useMemo, useState } from 'react';
import {
  Area,
  AreaChart,
  CartesianGrid,
  ResponsiveContainer,
  Tooltip,
  XAxis,
  YAxis,
} from 'recharts';
import { Activity, Database } from 'lucide-react';
import { Tabs } from '../ui/Tabs.jsx';
import { Badge } from '../ui/Badge.jsx';
import { ChartCard } from './ChartCard.jsx';

const RANGE_OPTIONS = [
  { id: '7d', label: '7D', points: 7 },
  { id: '30d', label: '30D', points: 10 },
  { id: '90d', label: '90D', points: 9 },
];

/**
 * Generates labeled calendar axis ticks with null values so the Recharts
 * frame is ready for FastAPI time-series data without plotting fake metrics.
 */
function buildEmptyAxis(rangeId) {
  const days = rangeId === '7d' ? 7 : rangeId === '30d' ? 30 : 90;
  const step = rangeId === '7d' ? 1 : rangeId === '30d' ? 3 : 10;
  const now = new Date();
  const points = [];

  for (let offset = days - 1; offset >= 0; offset -= step) {
    const dt = new Date(now);
    dt.setDate(now.getDate() - offset);
    points.push({
      label: dt.toLocaleDateString('en-US', { month: 'short', day: 'numeric' }),
      detections: null,
    });
  }

  return points;
}

export function ActivitySeriesChart({
  title = 'Observation Time-Series',
  subtitle = 'Ready to plot MongoDB-backed detections once FastAPI endpoints are connected',
  series = null,
}) {
  const [range, setRange] = useState('7d');

  const chartData = useMemo(() => {
    if (Array.isArray(series) && series.length > 0) return series;
    return buildEmptyAxis(range);
  }, [range, series]);

  const hasLiveSeries = Array.isArray(series) && series.length > 0;

  return (
    <ChartCard
      title={title}
      subtitle={subtitle}
      icon={Activity}
      action={
        <div className="flex items-center gap-2">
          <Badge variant={hasLiveSeries ? 'teal' : 'amber'}>
            {hasLiveSeries ? 'Live Series' : 'Schema Slot'}
          </Badge>
          <Tabs items={RANGE_OPTIONS} activeId={range} onChange={setRange} />
        </div>
      }
      footer={
        hasLiveSeries
          ? 'Showing live records returned by the configured backend service.'
          : 'Zero simulated detections plotted. Series binds automatically when backend history data is wired.'
      }
    >
      <ResponsiveContainer width="100%" height="100%">
        <AreaChart data={chartData} margin={{ top: 10, right: 12, left: -16, bottom: 4 }}>
          <CartesianGrid strokeDasharray="3 3" stroke="#1b3152" vertical={false} />
          <XAxis
            dataKey="label"
            tick={{ fill: '#6b88a8', fontSize: 11 }}
            axisLine={{ stroke: '#1b3152' }}
            tickLine={false}
          />
          <YAxis
            domain={[0, 10]}
            tick={{ fill: '#4c6887', fontSize: 11 }}
            axisLine={false}
            tickLine={false}
          />
          {hasLiveSeries ? (
            <>
              <Tooltip
                contentStyle={{
                  backgroundColor: '#0b1526',
                  borderColor: '#24426b',
                  borderRadius: 6,
                  fontSize: 12,
                  color: '#e6f0fa',
                }}
              />
              <Area
                type="monotone"
                dataKey="detections"
                stroke="#22d3ee"
                strokeWidth={2}
                fill="#06b6d4"
                fillOpacity={0.14}
              />
            </>
          ) : null}
        </AreaChart>
      </ResponsiveContainer>

      {!hasLiveSeries ? (
        <div className="pointer-events-none absolute inset-0 flex items-center justify-center px-6">
          <div className="flex max-w-sm items-start gap-2.5 rounded-md border border-ocean-600 bg-ocean-900/92 px-3.5 py-2.5 shadow-lg">
            <Database className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
            <div className="text-left">
              <p className="text-xs font-medium text-ice-100">Awaiting Backend Telemetry</p>
              <p className="mt-0.5 text-[11px] leading-relaxed text-ice-300">
                No fake metrics are generated. Connect the FastAPI history endpoint to render time-series trends.
              </p>
            </div>
          </div>
        </div>
      ) : null}
    </ChartCard>
  );
}

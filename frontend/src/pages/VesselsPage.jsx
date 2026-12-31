import { useState } from 'react';
import { Anchor, AlertTriangle, Database, Play, RefreshCw } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { vesselsService } from '../services/index.js';
import { useAsyncState, usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
  StatCard,
} from '../components/ui/index.js';

const COLUMNS = [
  { key: 'mmsi', label: 'MMSI', mono: true },
  { key: 'vessel_name', label: 'Vessel Name' },
  { key: 'flag', label: 'Flag', mono: true },
  { key: 'speed_display', label: 'Avg Speed (kn)', align: 'right', mono: true },
  { key: 'distance_display', label: 'Distance (km)', align: 'right', mono: true },
  { key: 'coords', label: 'Coordinates', mono: true },
  { key: 'period', label: 'Event Period', mono: true },
  { key: 'status', label: 'Screening' },
];

export default function VesselsPage() {
  const meta = getModuleById('vessels');
  usePageMeta(meta.name);

  const [startDate, setStartDate] = useState('2025-01-01');
  const [endDate, setEndDate] = useState('2025-01-31');
  const [flag, setFlag] = useState('');
  const [limit, setLimit] = useState('25');

  const snapshotState = useAsyncState(
    () => vesselsService.getSnapshot({ flag: flag.trim() || undefined }),
    { immediate: false }
  );

  const liveQueryState = useAsyncState(
    () =>
      vesselsService.getFishingActivity({
        start_date: startDate,
        end_date: endDate,
        flag: flag.trim() || undefined,
        limit: Number(limit) || 25,
      }),
    { immediate: false }
  );

  const activeData = liveQueryState.data || snapshotState.data || null;
  const activeRecords = Array.isArray(activeData?.records) ? activeData.records : [];
  const isSnapshot = activeData?.data_mode === 'saved_historical_snapshot';

  const rows = activeRecords.map((r, idx) => ({
    id: r.event_id || idx,
    mmsi: r.mmsi || '—',
    vessel_name: r.vessel_name || '—',
    flag: r.flag || '—',
    speed_display:
      typeof r.average_speed_knots === 'number' ? r.average_speed_knots.toFixed(2) : '—',
    distance_display:
      typeof r.total_distance_km === 'number' ? r.total_distance_km.toFixed(1) : '—',
    coords:
      typeof r.latitude === 'number' && typeof r.longitude === 'number'
        ? `${r.latitude.toFixed(3)}, ${r.longitude.toFixed(3)}`
        : '—',
    period: r.start ? `${r.start.slice(0, 10)} → ${r.end ? r.end.slice(0, 10) : '?'}` : '—',
    status: r.screening?.screening_status || '—',
  }));

  const avgSpeed =
    activeRecords.length > 0
      ? (
          activeRecords.reduce(
            (sum, r) => sum + (typeof r.average_speed_knots === 'number' ? r.average_speed_knots : 0),
            0
          ) / activeRecords.length
        ).toFixed(2)
      : '—';

  const reviewCount = activeRecords.filter(
    (r) => r.screening?.screening_status === 'REVIEW_REQUIRED'
  ).length;

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description="Global Fishing Watch (GFW) historical fishing-event retrieval and saved snapshot viewer. Does NOT claim live AIS tracking."
        statusBadge={
          <Badge variant="cyan">
            {isSnapshot ? 'Saved Historical Snapshot' : activeData ? 'GFW Historical API' : 'GFW API Wired'}
          </Badge>
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={Database}
            onClick={() => {
              liveQueryState.reset();
              snapshotState.execute();
            }}
            disabled={snapshotState.isLoading}
          >
            {snapshotState.isLoading ? 'Loading…' : 'Load Saved Snapshot'}
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-md border border-amber-500/40 bg-amber-500/8 px-3.5 py-2.5 text-xs text-amber-100">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
        <span>
          Source attribution: <strong>Global Fishing Watch</strong> (historical fishing events API v3). Live GFW queries require <code className="font-mono">GFW_API_TOKEN</code> in <code className="font-mono">ai_service/.env</code>. Use &ldquo;Load Saved Snapshot&rdquo; to inspect the verified local historical artifact (<code className="font-mono">gfw_activity_snapshot.json</code>).
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Events Displayed"
          value={activeData ? String(activeRecords.length) : '—'}
          sublabel={isSnapshot ? 'From saved snapshot' : activeData ? `Total matching: ${activeData.total_matching_events ?? '—'}` : 'Load data to populate'}
          icon={Anchor}
          accent="cyan"
        />
        <StatCard
          label="Review Flagged"
          value={activeData ? String(reviewCount) : '—'}
          sublabel="Preliminary indicators only"
          icon={AlertTriangle}
          accent="amber"
        />
        <StatCard
          label="Average Speed"
          value={avgSpeed}
          unit="kn"
          sublabel="Mean across returned events"
          icon={RefreshCw}
          accent="teal"
        />
        <StatCard
          label="Retrieved Timestamp"
          value={activeData?.retrieved_at ? activeData.retrieved_at.slice(0, 10) : '—'}
          sublabel={activeData?.data_mode || 'Awaiting request'}
          icon={Database}
          accent="slate"
        />
      </div>

      <Card className="space-y-4">
        <CardHeader
          title="Query Historical Fishing Activity"
          subtitle="GET /api/v1/vessels/fishing-activity (requires GFW_API_TOKEN)"
          icon={Anchor}
        />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            snapshotState.reset();
            liveQueryState.execute();
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-5"
        >
          <Input
            id="vessel-start"
            label="Start Date"
            type="date"
            value={startDate}
            onChange={(e) => setStartDate(e.target.value)}
          />
          <Input
            id="vessel-end"
            label="End Date"
            type="date"
            value={endDate}
            onChange={(e) => setEndDate(e.target.value)}
          />
          <Input
            id="vessel-flag"
            label="Flag (ISO3 optional)"
            placeholder="e.g. ARG, IND"
            value={flag}
            onChange={(e) => setFlag(e.target.value)}
          />
          <Input
            id="vessel-limit"
            label="Limit"
            type="number"
            value={limit}
            onChange={(e) => setLimit(e.target.value)}
          />
          <div className="flex items-end">
            <Button type="submit" variant="primary" size="sm" icon={Play} disabled={liveQueryState.isLoading}>
              {liveQueryState.isLoading ? 'Querying…' : 'Query GFW API'}
            </Button>
          </div>
        </form>
      </Card>

      <Card className="space-y-4">
        <CardHeader
          title="Fishing Event Records"
          subtitle={activeData ? `Source: ${activeData.source} · Mode: ${activeData.data_mode}` : 'Zero synthetic vessel positions fabricated'}
          icon={Database}
        />

        {liveQueryState.isLoading || snapshotState.isLoading ? (
          <LoadingState compact title="Loading fishing events" />
        ) : liveQueryState.isError ? (
          <ErrorState
            title="GFW API request failed"
            message={liveQueryState.error?.message}
            status={liveQueryState.error?.status}
            onRetry={() => liveQueryState.execute()}
            compact
          />
        ) : snapshotState.isError ? (
          <ErrorState
            title="Snapshot load failed"
            message={snapshotState.error?.message}
            status={snapshotState.error?.status}
            onRetry={() => snapshotState.execute()}
            compact
          />
        ) : (
          <DataTable
            columns={COLUMNS}
            rows={rows}
            emptyContent={
              <EmptyState
                icon={Anchor}
                title="No vessel events loaded yet"
                description="Click 'Load Saved Snapshot' for verified historical records or 'Query GFW API' when GFW_API_TOKEN is configured."
                compact
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

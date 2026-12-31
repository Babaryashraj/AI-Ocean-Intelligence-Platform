import { useState } from 'react';
import { AlertTriangle, Database, Search, ShieldAlert } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { illegalFishingService } from '../services/index.js';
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
  { key: 'vessel_name', label: 'Vessel Name' },
  { key: 'mmsi', label: 'MMSI', mono: true },
  { key: 'flag', label: 'Flag', mono: true },
  { key: 'indicators', label: 'Indicators' },
  { key: 'spatial_status', label: 'Spatial Status', mono: true },
  { key: 'coords', label: 'Coordinates', mono: true },
  { key: 'assessment', label: 'Assessment' },
];

const MPA_COLUMNS = [
  { key: 'id', label: 'MPA ID', mono: true },
  { key: 'label', label: 'Protected Area Label' },
];

export default function IllegalFishingPage() {
  const meta = getModuleById('illegal-fishing');
  usePageMeta(meta.name);

  const [mpaQuery, setMpaQuery] = useState('Burdwood');

  const snapshotState = useAsyncState(() => illegalFishingService.getAssessmentsSnapshot(), {
    immediate: false,
  });

  const mpaState = useAsyncState(
    () => illegalFishingService.searchMpaReference({ q: mpaQuery, page: 1, page_size: 20 }),
    { immediate: false }
  );

  const records = Array.isArray(snapshotState.data?.records) ? snapshotState.data.records : [];
  const rows = records.map((r, idx) => ({
    id: r.mmsi || idx,
    vessel_name: r.vessel_name || '—',
    mmsi: r.mmsi || '—',
    flag: r.flag || '—',
    indicators: Array.isArray(r.indicators) ? r.indicators.join(', ') : '—',
    spatial_status: r.spatial_status || '—',
    coords:
      typeof r.latitude === 'number' && typeof r.longitude === 'number'
        ? `${r.latitude.toFixed(3)}, ${r.longitude.toFixed(3)}`
        : '—',
    assessment: r.assessment || '—',
  }));

  const mpaRows = (mpaState.data?.entries || []).map((e) => ({
    id: e.id,
    label: e.label,
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description="Preliminary IUU risk screening using Global Fishing Watch indicators and protected-area reference data. Indicators do NOT prove illegal fishing."
        statusBadge={<Badge variant="cyan">FastAPI Wired</Badge>}
        actions={
          <Button
            variant="primary"
            size="sm"
            icon={Database}
            onClick={() => snapshotState.execute()}
            disabled={snapshotState.isLoading}
          >
            {snapshotState.isLoading ? 'Loading…' : 'Load Saved Assessments'}
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-100">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
        <span>
          <strong>Legal &amp; Scientific Notice:</strong> Preliminary screening indicators (including authorization mismatch or MPA association) require independent verification and <strong>do not confirm illegal activity</strong>. Note: <code className="font-mono">gfw_mpa_reference.json</code> provides 17,524 ID/label records only; raw polygon boundary files are not bundled in this workspace.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Saved Assessments"
          value={snapshotState.data ? String(records.length) : '—'}
          sublabel="From final_fishing_assessment.json"
          icon={ShieldAlert}
          accent="amber"
        />
        <StatCard
          label="Confirmed Illegal"
          value={snapshotState.data ? '0' : '—'}
          sublabel="Screening never confirms offences"
          icon={AlertTriangle}
          accent="slate"
        />
        <StatCard
          label="Polygon Geometries"
          value={snapshotState.data ? (snapshotState.data.polygon_geometries_present ? 'Yes' : 'Not Bundled') : '—'}
          sublabel="IDs/labels reference only"
          icon={Database}
          accent="cyan"
        />
        <StatCard
          label="MPA Reference Hits"
          value={mpaState.data ? String(mpaState.data.total_entries) : '—'}
          sublabel="Out of 17,524 GFW entries"
          icon={Search}
          accent="teal"
        />
      </div>

      <Card className="space-y-4">
        <CardHeader
          title="Saved Risk Screening Assessments"
          subtitle="GET /api/v1/illegal-fishing/assessments-snapshot"
          icon={ShieldAlert}
        />
        {snapshotState.isLoading ? (
          <LoadingState compact title="Loading saved assessments" />
        ) : snapshotState.isError ? (
          <ErrorState
            title="Could not load saved assessments"
            message={snapshotState.error?.message}
            onRetry={() => snapshotState.execute()}
            compact
          />
        ) : (
          <DataTable
            columns={COLUMNS}
            rows={rows}
            emptyContent={
              <EmptyState
                icon={ShieldAlert}
                title="No assessments loaded yet"
                description="Click 'Load Saved Assessments' to inspect the historical screening records stored in models/illegal_fishing/."
                compact
              />
            }
          />
        )}
      </Card>

      <Card className="space-y-4">
        <CardHeader
          title="Global Fishing Watch MPA Reference Lookup"
          subtitle="GET /api/v1/illegal-fishing/mpa-reference (17,524 ID/label entries)"
          icon={Search}
        />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            mpaState.execute();
          }}
          className="flex flex-wrap items-end gap-3"
        >
          <div className="min-w-[240px] flex-1">
            <Input
              id="mpa-search"
              label="Search Protected Area Name or ID"
              placeholder="e.g. Burdwood, Yaganes, Marine Reserve"
              value={mpaQuery}
              onChange={(e) => setMpaQuery(e.target.value)}
            />
          </div>
          <Button type="submit" variant="secondary" size="sm" icon={Search} disabled={mpaState.isLoading}>
            {mpaState.isLoading ? 'Searching…' : 'Search Reference'}
          </Button>
        </form>

        {mpaState.isLoading ? (
          <LoadingState compact title="Searching MPA reference table" />
        ) : mpaState.isError ? (
          <ErrorState
            title="MPA reference lookup failed"
            message={mpaState.error?.message}
            compact
          />
        ) : (
          <DataTable
            columns={MPA_COLUMNS}
            rows={mpaRows}
            emptyContent={
              <EmptyState
                icon={Search}
                title="Enter a search term"
                description="Searches the local gfw_mpa_reference.json table (no polygon geometry included)."
                compact
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

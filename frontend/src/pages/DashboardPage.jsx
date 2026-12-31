import { useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  Activity,
  Anchor,
  ArrowRight,
  Briefcase,
  CheckCircle2,
  ClipboardCheck,
  CloudLightning,
  Droplets,
  FileText,
  Fish,
  Flower2,
  History,
  Map,
  RefreshCw,
  ScanSearch,
  Send,
  Server,
  Trash2,
} from 'lucide-react';
import { MAP_BASIN_PRESETS, PLATFORM_MODULES } from '../config/modules.js';
import { env } from '../config/env.js';
import { dashboardService } from '../services/index.js';
import { useAsyncState, useLocalSettings, usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  LoadingState,
  PageHeader,
  StatCard,
  StatusIndicator,
} from '../components/ui/index.js';
import { ActivitySeriesChart } from '../components/charts/ActivitySeriesChart.jsx';
import { ModuleReadinessChart } from '../components/charts/ModuleReadinessChart.jsx';
import { MarineMapCanvas } from '../components/map/MarineMapCanvas.jsx';

export default function DashboardPage() {
  usePageMeta('Dashboard');
  const navigate = useNavigate();
  const { settings } = useLocalSettings();
  const [basinId, setBasinId] = useState(settings.defaultBasinId);

  const overviewState = useAsyncState(() => dashboardService.getOverview(), {
    immediate: true,
  });

  const activityState = useAsyncState(() => dashboardService.listRecords({ page: 1, page_size: 5 }), {
    immediate: true,
  });

  const handleRefresh = () => {
    overviewState.execute();
    activityState.execute();
  };

  useEffect(() => {
    if (settings.defaultBasinId && settings.defaultBasinId !== basinId) {
      setBasinId(settings.defaultBasinId);
    }
  }, [settings.defaultBasinId]);

  const overview = overviewState.data;
  const modelsMap = overview?.models?.status_map || {};
  const counts = overview?.counts || {};
  const snapshots = overview?.snapshots || {};
  const weather = overview?.weather || {};

  const wiredModules = PLATFORM_MODULES.filter((m) => m.apiStatus === 'connected');
  const pendingModules = PLATFORM_MODULES.filter((m) => m.apiStatus === 'pending-config');

  const formatCount = (val) => (typeof val === 'number' ? String(val) : 'Unavailable');

  const modelStatusLabel = (key) => {
    const st = modelsMap[key];
    if (!st) return overviewState.isLoading ? 'Checking…' : 'Unavailable';
    if (st === 'loaded') return 'On-demand';
    return st;
  };

  const modelCardStatus = (key) => (modelsMap[key] === 'loaded' ? 'ready' : 'pending-config');

  const domainCards = [
    {
      id: 'debris',
      label: 'Marine Debris',
      value: modelStatusLabel('marine_debris'),
      sublabel: modelsMap.marine_debris === 'loaded' ? 'YOLOv8x loaded · no DB feed' : 'Model status unavailable',
      icon: Trash2,
      accent: 'cyan',
      status: modelCardStatus('marine_debris'),
      route: '/debris-detection',
    },
    {
      id: 'oil-spill',
      label: 'Oil Spills',
      value: modelStatusLabel('oil_spill'),
      sublabel: modelsMap.oil_spill === 'loaded' ? 'U-Net++ loaded · no DB feed' : 'Model status unavailable',
      icon: Droplets,
      accent: 'amber',
      status: modelCardStatus('oil_spill'),
      route: '/oil-spill',
    },
    {
      id: 'hab',
      label: 'HAB Monitoring',
      value: modelStatusLabel('hab'),
      sublabel: modelsMap.hab === 'loaded' ? 'ResNet18 loaded · no DB feed' : 'Model status unavailable',
      icon: Activity,
      accent: 'teal',
      status: modelCardStatus('hab'),
      route: '/hab-detection',
    },
    {
      id: 'coral',
      label: 'Coral Observations',
      value:
        modelsMap.coral_reef === 'loaded' && modelsMap.coral_bleaching === 'loaded'
          ? '2 models ready'
          : modelStatusLabel('coral_reef'),
      sublabel: 'SegFormer + BioCLIP 2.5 · on-demand',
      icon: Flower2,
      accent: 'teal',
      status:
        modelsMap.coral_reef === 'loaded' || modelsMap.coral_bleaching === 'loaded'
          ? 'ready'
          : 'pending-config',
      route: '/coral-bleaching',
    },
    {
      id: 'marine-animals',
      label: 'Marine Animals',
      value: modelStatusLabel('marine_animals'),
      sublabel: modelsMap.marine_animals === 'loaded' ? 'YOLO11x (29 benthic classes)' : 'Model status unavailable',
      icon: Fish,
      accent: 'cyan',
      status: modelCardStatus('marine_animals'),
      route: '/marine-animals',
    },
    {
      id: 'weather',
      label: 'Cyclone & Weather',
      value: weather.credentials_configured ? 'IMD Ready' : overview ? 'Key Needed' : 'Unavailable',
      sublabel: weather.credentials_configured
        ? 'Live IMD credentials configured'
        : 'IMD API credentials not set on backend',
      icon: CloudLightning,
      accent: 'slate',
      status: weather.credentials_configured ? 'ready' : 'pending-config',
      route: '/weather',
    },
    {
      id: 'vessels',
      label: 'Vessel Activity',
      value:
        typeof snapshots.vessels_snapshot_records === 'number'
          ? String(snapshots.vessels_snapshot_records)
          : 'Unavailable',
      sublabel: snapshots.gfw_live_configured
        ? 'Saved snapshot + GFW token set'
        : 'Saved historical GFW snapshot (not live AIS)',
      icon: Anchor,
      accent: 'cyan',
      status: typeof snapshots.vessels_snapshot_records === 'number' ? 'ready' : 'pending-config',
      route: '/vessels',
    },
  ];

  const workflowCards = [
    {
      id: 'incidents',
      label: 'Total Incidents',
      value: formatCount(counts.total_incidents ?? counts.open_incidents),
      sublabel: overview?.storage?.connected ? `Source: ${overview.storage.backend}` : 'MongoDB unavailable',
      icon: ScanSearch,
      accent: 'cyan',
      status: typeof (counts.total_incidents ?? counts.open_incidents) === 'number' ? 'ready' : 'pending-config',
      route: '/environmental-intelligence',
    },
    {
      id: 'reports',
      label: 'Generated Reports',
      value: formatCount(counts.generated_reports),
      sublabel: overview?.gemini?.api_key_configured ? `Gemini key set (${overview.gemini.model})` : 'Gemini status unavailable',
      icon: FileText,
      accent: 'teal',
      status: typeof counts.generated_reports === 'number' ? 'ready' : 'pending-config',
      route: '/ai-report-center',
    },
    {
      id: 'pending-approvals',
      label: 'Pending Approvals',
      value: formatCount(counts.pending_approvals),
      sublabel: 'Draft reports awaiting human review',
      icon: ClipboardCheck,
      accent: 'amber',
      status: typeof counts.pending_approvals === 'number' ? 'ready' : 'pending-config',
      route: '/ai-report-center',
    },
    {
      id: 'submissions',
      label: 'Gov Submissions',
      value: formatCount(counts.government_submissions),
      sublabel: 'Acknowledgement-backed manual records',
      icon: Send,
      accent: 'amber',
      status: typeof counts.government_submissions === 'number' ? 'ready' : 'pending-config',
      route: '/government-submissions',
    },
    {
      id: 'active-cases',
      label: 'Active Cases',
      value: formatCount(counts.active_cases),
      sublabel: 'Not yet closed or rejected',
      icon: Briefcase,
      accent: 'cyan',
      status: typeof counts.active_cases === 'number' ? 'ready' : 'pending-config',
      route: '/case-tracking',
    },
    {
      id: 'resolved-cases',
      label: 'Resolved Cases',
      value: formatCount(counts.resolved_cases),
      sublabel: 'Awaiting verification or closed',
      icon: CheckCircle2,
      accent: 'teal',
      status: typeof counts.resolved_cases === 'number' ? 'ready' : 'pending-config',
      route: '/case-tracking',
    },
  ];

  return (
    <div className="space-y-6">
      <PageHeader
        category="Core Operations"
        title="Ocean Intelligence Dashboard"
        description="Unified monitoring console backed by live FastAPI endpoints and MongoDB Atlas. Unavailable feeds are reported honestly — zero fabricated counts or detections."
        statusBadge={
          <Badge variant={overview ? 'teal' : overviewState.isError ? 'red' : 'neutral'}>
            {overview
              ? `Connected (${overview.models?.all_loaded ?? 0}/${overview.models?.all_expected ?? 6} models)`
              : overviewState.isError
                ? 'Backend Unreachable'
                : 'Connecting…'}
          </Badge>
        }
        actions={
          <>
            <Button
              variant="secondary"
              size="sm"
              icon={RefreshCw}
              onClick={handleRefresh}
              disabled={overviewState.isLoading}
            >
              {overviewState.isLoading ? 'Refreshing…' : 'Refresh Dashboard'}
            </Button>
            <Button
              variant="primary"
              size="sm"
              icon={Map}
              onClick={() => navigate('/marine-map')}
            >
              Open Full Map
            </Button>
          </>
        }
      />

      {overview ? (
        <div className="rounded-lg border border-teal-500/35 bg-teal-500/8 px-4 py-3 text-xs">
          <div className="flex flex-wrap items-center justify-between gap-2">
            <span className="font-semibold text-teal-300">
              FastAPI Connected ({env.apiBaseUrl}) · Device: {overview.device || 'cpu'} · Storage:{' '}
              {overview.storage?.connected ? `${overview.storage.backend} (connected)` : `unavailable`}
            </span>
            <span className="font-mono text-ice-300">
              Models Loaded: {overview.models?.all_loaded ?? 0} / {overview.models?.all_expected ?? 6} ·
              Gemini: {overview.gemini?.api_key_configured ? overview.gemini.model : 'key missing'}
            </span>
          </div>
          <div className="mt-2 flex flex-wrap gap-2">
            {Object.entries(modelsMap).map(([name, status]) => (
              <Badge key={name} variant={status === 'loaded' ? 'teal' : 'amber'} size="sm">
                {name}: {status}
              </Badge>
            ))}
          </div>
          {overview.storage?.error && (
            <div className="mt-2 text-amber-200">Storage warning: {overview.storage.error}</div>
          )}
        </div>
      ) : overviewState.isError ? (
        <ErrorState
          title="Could not load live dashboard summary"
          message={overviewState.error?.message}
          code={overviewState.error?.code}
          onRetry={handleRefresh}
          compact
        />
      ) : (
        <LoadingState
          title="Connecting to FastAPI backend"
          description={`Fetching live status from ${env.apiBaseUrl}/api/v1/dashboard/summary.`}
          compact
        />
      )}

      {/* Environmental & Reporting Workflow Counts */}
      <div>
        <h2 className="mb-2 text-xs font-semibold tracking-wider text-ice-300 uppercase">
          Environmental Intelligence & Case Lifecycle (MongoDB Atlas)
        </h2>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-5">
          {workflowCards.map((item) => (
            <StatCard
              key={item.id}
              label={item.label}
              value={item.value}
              sublabel={item.sublabel}
              icon={item.icon}
              accent={item.accent}
              status={item.status}
              onClick={() => navigate(item.route)}
            />
          ))}
        </div>
        {counts.incidents_by_category && (
          <div className="mt-3 rounded border border-ocean-700 bg-ocean-950/60 p-3">
            <h3 className="mb-2 text-xs font-semibold text-ice-200">Incident categories</h3>
            {Object.keys(counts.incidents_by_category).length ? (
              <div className="flex flex-wrap gap-2">
                {Object.entries(counts.incidents_by_category).map(([category, total]) => (
                  <Badge key={category} variant="cyan">{category.replaceAll('_', ' ')} · {total}</Badge>
                ))}
              </div>
            ) : <p className="text-xs text-ice-400">No incidents recorded.</p>}
          </div>
        )}
      </div>

      {/* Detection & Monitoring Modules */}
      <div>
        <h2 className="mb-2 text-xs font-semibold tracking-wider text-ice-300 uppercase">
          Detection Models & Telemetry Feeds (Honest Availability)
        </h2>
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4 xl:grid-cols-7">
          {domainCards.map((item) => (
            <StatCard
              key={item.id}
              label={item.label}
              value={item.value}
              sublabel={item.sublabel}
              icon={item.icon}
              accent={item.accent}
              status={item.status}
              onClick={() => navigate(item.route)}
            />
          ))}
        </div>
      </div>

      {/* Map + Recent Monitoring Activity */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="flex flex-col gap-4 xl:col-span-8">
          <CardHeader
            title="Marine Basin Overview Map"
            subtitle="Interactive Leaflet canvas — no simulated vessel or hazard markers plotted"
            icon={Map}
            action={
              <div className="flex flex-wrap items-center gap-2">
                <select
                  aria-label="Select ocean basin"
                  value={basinId}
                  onChange={(e) => setBasinId(e.target.value)}
                  className="rounded-md border border-ocean-600 bg-ocean-900 px-2.5 py-1 text-xs text-ice-200 focus:border-cyan-400 focus:outline-none"
                >
                  {MAP_BASIN_PRESETS.map((preset) => (
                    <option key={preset.id} value={preset.id} className="bg-ocean-900">
                      {preset.label}
                    </option>
                  ))}
                </select>
                <Link
                  to="/marine-map"
                  className="inline-flex items-center gap-1 rounded-md border border-ocean-600 bg-ocean-800 px-2.5 py-1 text-xs font-medium text-cyan-300 transition-colors hover:border-cyan-500/40"
                >
                  Expand
                  <ArrowRight className="h-3 w-3" />
                </Link>
              </div>
            }
          />
          <MarineMapCanvas
            basinId={basinId}
            basemapId={settings.basemapId}
            showGraticule={settings.showGraticule}
            coordinateFormat={settings.coordinateFormat}
            heightClass="h-[340px]"
          />
        </Card>

        <Card className="flex flex-col gap-4 xl:col-span-4">
          <CardHeader
            title="Recent Vessel Snapshot Activity"
            subtitle="Saved historical Global Fishing Watch events"
            icon={History}
            action={
              <Link to="/vessels" className="text-xs font-medium text-cyan-400 hover:text-cyan-300">
                View all
              </Link>
            }
          />

          <div className="flex flex-1 flex-col justify-center">
            {activityState.isLoading ? (
              <LoadingState
                title="Loading vessel snapshot"
                description="Querying GET /api/v1/vessels/snapshot."
                compact
              />
            ) : activityState.isError ? (
              <ErrorState
                title="Activity feed unavailable"
                message={activityState.error?.message}
                code={activityState.error?.code}
                onRetry={() => activityState.execute()}
                compact
              />
            ) : activityState.data?.records?.length > 0 ? (
              <div className="space-y-2">
                {activityState.data.records.slice(0, 5).map((rec, idx) => (
                  <div
                    key={rec.event_id || idx}
                    className="rounded-md border border-ocean-700 bg-ocean-900/75 px-3 py-2 text-xs"
                  >
                    <div className="flex items-center justify-between gap-2">
                      <span className="font-medium text-ice-100">
                        {rec.vessel_name || 'Unknown Vessel'}
                      </span>
                      <Badge variant="cyan" size="sm">
                        {rec.flag || '—'}
                      </Badge>
                    </div>
                    <div className="mt-1 flex items-center justify-between gap-2 font-mono text-[10px] text-ice-400">
                      <span>MMSI {rec.mmsi || '—'}</span>
                      <span>{rec.start ? rec.start.slice(0, 10) : '—'}</span>
                    </div>
                  </div>
                ))}
                <div className="text-[10px] text-ice-400">
                  Source: saved historical GFW snapshot ({snapshots.vessels_snapshot_records ?? '—'} total records; not live AIS).
                </div>
              </div>
            ) : (
              <EmptyState
                icon={History}
                title="No snapshot records available"
                description="No saved vessel snapshot records were returned by FastAPI."
                compact
              />
            )}
          </div>
        </Card>
      </div>

      {/* Analytics Charts */}
      <div className="grid grid-cols-1 gap-5 lg:grid-cols-2">
        <ActivitySeriesChart />
        <ModuleReadinessChart />
      </div>

      {/* Module Availability / Integration Status */}
      <Card>
        <CardHeader
          title="Module Availability & API Wiring Status"
          subtitle={`${PLATFORM_MODULES.length} frontend routes — ${wiredModules.length} wired to FastAPI, ${pendingModules.length} pending model/checkpoint`}
          icon={Server}
          action={
            <Link to="/settings" className="text-xs font-medium text-cyan-400 hover:text-cyan-300">
              Configure environment
            </Link>
          }
        />

        <div className="mt-4 grid grid-cols-1 gap-2.5 sm:grid-cols-2 lg:grid-cols-3 xl:grid-cols-4">
          {PLATFORM_MODULES.map((mod) => (
            <Link
              key={mod.id}
              to={mod.route}
              className="group flex items-start justify-between gap-3 rounded-md border border-ocean-700 bg-ocean-900/70 px-3 py-2.5 transition-colors hover:border-cyan-500/40 hover:bg-ocean-800/80"
            >
              <div className="min-w-0">
                <div className="truncate text-xs font-medium text-ice-100 group-hover:text-cyan-300">
                  {mod.shortName}
                </div>
                <div className="mt-0.5 truncate font-mono text-[10px] text-ice-400">
                  {mod.analyzeEndpoint || mod.statusEndpoint || mod.route}
                </div>
              </div>
              <div className="shrink-0 pt-0.5">
                <StatusIndicator
                  status={
                    mod.apiStatus === 'local-only'
                      ? 'local-only'
                      : mod.apiStatus === 'connected'
                        ? 'connected'
                        : 'pending-config'
                  }
                  label={
                    mod.apiStatus === 'local-only'
                      ? 'Local'
                      : mod.apiStatus === 'connected'
                        ? 'Wired'
                        : 'Pending'
                  }
                />
              </div>
            </Link>
          ))}
        </div>
      </Card>
    </div>
  );
}

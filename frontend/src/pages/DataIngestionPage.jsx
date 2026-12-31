import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Cpu,
  Database,
  Play,
  RefreshCw,
  Satellite,
  ShieldAlert,
} from 'lucide-react';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { ingestionService, modelsOrchestrationService } from '../services/index.js';
import { usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  Select,
  StatusIndicator,
  Toggle,
} from '../components/ui/index.js';

const SOURCE_OPTIONS = [
  { value: 'manual_image_upload', label: 'Manual RGB Image Upload' },
  { value: 'geotiff_upload', label: 'GeoTIFF Satellite/SAR Upload' },
  { value: 'sentinel1_sar', label: 'Sentinel-1 SAR (CDSE STAC)' },
  { value: 'sentinel2_optical', label: 'Sentinel-2 Optical (CDSE STAC)' },
  { value: 'copernicus_marine', label: 'Copernicus Marine (CMEMS)' },
  { value: 'imd_weather', label: 'IMD Weather (cityforecast)' },
  { value: 'gfw_vessels', label: 'Global Fishing Watch (Historical)' },
];

export default function DataIngestionPage() {
  usePageMeta('Data Ingestion & Model Audit');
  const { session, hasRole } = useIdentity();
  const token = session?.access_token || null;
  const canCreateJobs = hasRole('researcher', 'government_admin', 'platform_admin');
  const canRetryJobs = hasRole('government_admin', 'platform_admin');
  const isAdmin = hasRole('platform_admin');

  const [sources, setSources] = useState([]);
  const [schedulerNote, setSchedulerNote] = useState('');
  const [scheduler, setScheduler] = useState(null);
  const [schedulerInterval, setSchedulerInterval] = useState(300);
  const [inventory, setInventory] = useState(null);
  const [readiness, setReadiness] = useState(null);
  const [verifySha, setVerifySha] = useState(false);

  const [jobs, setJobs] = useState([]);
  const [failures, setFailures] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState(null);
  const [actionMsg, setActionMsg] = useState(null);
  const [probeResult, setProbeResult] = useState(null);

  const [jobForm, setJobForm] = useState({
    source_id: 'sentinel1_sar',
    min_lat: '',
    max_lat: '',
    min_lon: '',
    max_lon: '',
    start_date: '',
    end_date: '',
    note: '',
  });

  const loadAll = useCallback(async () => {
    setLoading(true);
    setError(null);
    try {
      const [srcRes, invRes, readyRes] = await Promise.all([
        ingestionService.listSources(),
        modelsOrchestrationService.getInventory(verifySha),
        modelsOrchestrationService.getReadiness(),
      ]);
      setSources(srcRes.sources || []);
      setSchedulerNote(srcRes.scheduler_note || '');
      if (srcRes.scheduler) {
        setScheduler(srcRes.scheduler);
        setSchedulerInterval(Number(srcRes.scheduler.interval_seconds || 300));
      }
      setInventory(invRes);
      setReadiness(readyRes);

      if (token && canCreateJobs) {
        const [jobsRes, failRes] = await Promise.all([
          ingestionService.listJobs(token).catch(() => ({ jobs: [] })),
          ingestionService.listFailures(token).catch(() => ({ failures: [] })),
        ]);
        setJobs(jobsRes.jobs || []);
        setFailures(failRes.failures || []);
      } else {
        setJobs([]);
        setFailures([]);
      }
    } catch (err) {
      setError(err?.message || 'Failed to load ingestion and model readiness data.');
    } finally {
      setLoading(false);
    }
  }, [verifySha, token, canCreateJobs]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const handleCreateJob = async (e) => {
    e.preventDefault();
    if (!token || !canCreateJobs) return;
    setActionMsg(null);
    setError(null);
    const payload = { source_id: jobForm.source_id };
    if (jobForm.min_lat !== '' && jobForm.max_lat !== '' && jobForm.min_lon !== '' && jobForm.max_lon !== '') {
      payload.min_lat = Number(jobForm.min_lat);
      payload.max_lat = Number(jobForm.max_lat);
      payload.min_lon = Number(jobForm.min_lon);
      payload.max_lon = Number(jobForm.max_lon);
    }
    if (jobForm.start_date) payload.start_date = jobForm.start_date;
    if (jobForm.end_date) payload.end_date = jobForm.end_date;
    if (jobForm.note.trim()) payload.note = jobForm.note.trim();

    try {
      const res = await ingestionService.createJob(payload, token);
      setActionMsg(`Ingestion job status: ${res.status}${res.duplicate_of ? ` (duplicate of ${res.duplicate_of})` : ''}`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to create ingestion job.');
    }
  };

  const handleRetryJob = async (jobId) => {
    if (!token || !canRetryJobs) return;
    setActionMsg(null);
    try {
      const res = await ingestionService.retryJob(jobId, token);
      setActionMsg(`Retry attempted: ${res.job?.status} (attempt ${res.job?.attempt_count}/${res.job?.max_attempts})`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Retry failed.');
    }
  };

  const handleProbeModel = async (modelKey) => {
    if (!token || !isAdmin) return;
    setProbeResult(null);
    try {
      const res = await modelsOrchestrationService.probeModel(modelKey, token);
      setProbeResult(res);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Model probe failed.');
    }
  };

  const handleToggleScheduler = async (enabled) => {
    if (!token || !isAdmin) return;
    setActionMsg(null);
    setError(null);
    try {
      const res = await ingestionService.configureScheduler(
        { enabled, interval_seconds: Math.max(30, Number(schedulerInterval) || 300) },
        token
      );
      setScheduler(res);
      setActionMsg(`Ingestion scheduler ${res.running ? 'enabled and running' : 'stopped'}.`);
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to update ingestion scheduler.');
    }
  };

  const handleRunSchedulerNow = async () => {
    if (!token || !canRetryJobs) return;
    setActionMsg(null);
    setError(null);
    try {
      const res = await ingestionService.runSchedulerNow(token);
      setActionMsg(
        `Scheduler pass finished: checked ${res.queued_checked ?? 0}, processed ${res.processed ?? 0}, blocked by missing credentials ${res.blocked_credentials ?? 0}, skipped concurrent ${res.skipped_concurrent ?? 0}.`
      );
      await loadAll();
    } catch (err) {
      setError(err?.message || 'Failed to run scheduler cycle.');
    }
  };

  const externalServices = readiness?.external_services || {};

  return (
    <div className="space-y-6">
      <PageHeader
        category="Environmental Intelligence"
        title="Data Ingestion & Model Orchestration"
        description="Unified adapter readiness across satellite, ocean, weather, and vessel sources alongside live checkpoint audits for the six integrated AI models."
        statusBadge={<Badge variant="cyan">EPSG:4326 + Honest Readiness</Badge>}
        actions={
          <Button variant="secondary" size="sm" icon={RefreshCw} onClick={loadAll} disabled={loading}>
            {loading ? 'Refreshing…' : 'Refresh Audit'}
          </Button>
        }
      />

      {error ? <ErrorState title="Audit request failed" message={error} onRetry={loadAll} compact /> : null}

      {actionMsg ? (
        <div role="status" className="rounded-md border border-teal-500/35 bg-teal-500/10 px-4 py-2.5 text-xs text-teal-200">
          {actionMsg}
        </div>
      ) : null}

      {/* Combined External Service Readiness */}
      <Card className="space-y-4">
        <CardHeader
          title="External Service & Infrastructure Readiness"
          subtitle="Live environment flags reported by FastAPI (no secret values exposed)"
          icon={Database}
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          {Object.entries(externalServices).map(([key, info]) => {
            const configured =
              key === 'rate_limiter'
                ? info?.active_backend === 'mongodb' || info?.backend === 'mongodb'
                : key === 'reverse_geocode'
                  ? Boolean(info?.status && !['not_configured', 'credentials_required'].includes(info.status))
                  : Boolean(info?.configured);
            const label =
              key === 'rate_limiter'
                ? `${info?.active_backend || info?.backend || 'memory'} (${info?.configured_mode || 'auto'})`
                : key === 'reverse_geocode'
                  ? info?.status || info?.provider || 'unknown'
                  : configured
                    ? 'Configured'
                    : 'Not Configured';
            return (
              <div key={key} className="rounded-md border border-ocean-700 bg-ocean-900/70 p-3 text-xs">
                <div className="font-mono text-[10px] tracking-wider text-ice-400 uppercase">
                  {key.replaceAll('_', ' ')}
                </div>
                <div className="mt-1.5">
                  <StatusIndicator status={configured ? 'ready' : 'pending-config'} label={label} />
                </div>
              </div>
            );
          })}
        </div>
      </Card>

      {/* Ingestion Source Adapters & Scheduler */}
      <Card className="space-y-4">
        <CardHeader
          title="Marine Data Ingestion Adapters"
          subtitle={schedulerNote || 'Manual upload, GeoTIFF, STAC, CMEMS, IMD, and GFW adapters'}
          icon={Satellite}
          action={
            <div className="flex flex-wrap items-center gap-2">
              <Badge variant={scheduler?.running ? 'teal' : 'amber'}>
                {scheduler?.running ? `Scheduler ON (${scheduler.interval_seconds}s)` : 'Scheduler OFF'}
              </Badge>
              {canRetryJobs ? (
                <Button variant="secondary" size="sm" icon={Play} onClick={handleRunSchedulerNow} disabled={loading}>
                  Run Due Now
                </Button>
              ) : null}
            </div>
          }
        />
        {isAdmin && scheduler ? (
          <div className="flex flex-wrap items-end justify-between gap-3 rounded-md border border-ocean-700 bg-ocean-900/70 p-3 text-xs">
            <div className="space-y-0.5 text-[11px] text-ice-300">
              <div>
                Cycles: <span className="font-mono text-ice-100">{scheduler.cycle_count ?? 0}</span> · Active sources:{' '}
                <span className="font-mono text-ice-100">{(scheduler.active_sources || []).join(', ') || 'none'}</span>
              </div>
              <div className="font-mono text-[10px] text-ice-400">
                Last run: {scheduler.last_run_at || 'never'} · Next run: {scheduler.next_run_at || 'disabled'}
              </div>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <input
                type="number"
                min={30}
                max={86400}
                value={schedulerInterval}
                onChange={(e) => setSchedulerInterval(e.target.value)}
                className="w-24 rounded border border-ocean-600 bg-ocean-950 px-2 py-1 font-mono text-[11px] text-ice-100"
                aria-label="Scheduler interval seconds"
              />
              <Button
                variant={scheduler.running ? 'secondary' : 'primary'}
                size="sm"
                onClick={() => handleToggleScheduler(!scheduler.running)}
              >
                {scheduler.running ? 'Disable Scheduler' : 'Enable Scheduler'}
              </Button>
            </div>
          </div>
        ) : null}
        <div className="grid grid-cols-1 gap-3 md:grid-cols-2 xl:grid-cols-3">
          {sources.map((src) => (
            <div key={src.id} className="space-y-2 rounded-md border border-ocean-700 bg-ocean-900/60 p-3.5 text-xs">
              <div className="flex items-start justify-between gap-2">
                <div className="font-semibold text-ice-100">{src.name}</div>
                <Badge variant={src.credentials_configured ? 'teal' : 'amber'}>
                  {src.status.replaceAll('_', ' ')}
                </Badge>
              </div>
              <p className="text-[11px] leading-relaxed text-ice-300">{src.description}</p>
              <div className="font-mono text-[10px] text-ice-400">CRS: {src.crs}</div>
              {(src.required_env || []).length > 0 ? (
                <div className="font-mono text-[10px] text-amber-200/85">
                  Env: {src.required_env.join(', ')}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </Card>

      {/* Job Trigger + Jobs & Failure Log */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="space-y-4 xl:col-span-5">
          <CardHeader
            title="Queue Ingestion Job"
            subtitle="SHA-256 deduplicated · EPSG:4326 bbox validated"
            icon={Play}
          />
          {!canCreateJobs ? (
            <EmptyState
              icon={ShieldAlert}
              title="Researcher or admin role required"
              description="Sign in with a researcher, government admin, or platform admin account to create and view ingestion jobs."
              compact
            />
          ) : (
            <form onSubmit={handleCreateJob} className="space-y-3">
              <Select
                id="ing-source"
                label="Data Source Adapter"
                value={jobForm.source_id}
                onChange={(e) => setJobForm((p) => ({ ...p, source_id: e.target.value }))}
                options={SOURCE_OPTIONS}
              />
              <div className="grid grid-cols-2 gap-2.5">
                <Input
                  id="ing-min-lat"
                  label="Min Lat"
                  type="number"
                  step="any"
                  value={jobForm.min_lat}
                  onChange={(e) => setJobForm((p) => ({ ...p, min_lat: e.target.value }))}
                />
                <Input
                  id="ing-max-lat"
                  label="Max Lat"
                  type="number"
                  step="any"
                  value={jobForm.max_lat}
                  onChange={(e) => setJobForm((p) => ({ ...p, max_lat: e.target.value }))}
                />
                <Input
                  id="ing-min-lon"
                  label="Min Lon"
                  type="number"
                  step="any"
                  value={jobForm.min_lon}
                  onChange={(e) => setJobForm((p) => ({ ...p, min_lon: e.target.value }))}
                />
                <Input
                  id="ing-max-lon"
                  label="Max Lon"
                  type="number"
                  step="any"
                  value={jobForm.max_lon}
                  onChange={(e) => setJobForm((p) => ({ ...p, max_lon: e.target.value }))}
                />
              </div>
              <div className="grid grid-cols-2 gap-2.5">
                <Input
                  id="ing-start"
                  label="Start Date"
                  type="date"
                  value={jobForm.start_date}
                  onChange={(e) => setJobForm((p) => ({ ...p, start_date: e.target.value }))}
                />
                <Input
                  id="ing-end"
                  label="End Date"
                  type="date"
                  value={jobForm.end_date}
                  onChange={(e) => setJobForm((p) => ({ ...p, end_date: e.target.value }))}
                />
              </div>
              <Input
                id="ing-note"
                label="Job Note (optional)"
                placeholder="Region or study reference"
                value={jobForm.note}
                onChange={(e) => setJobForm((p) => ({ ...p, note: e.target.value }))}
              />
              <Button type="submit" variant="primary" size="sm" icon={Play}>
                Create Ingestion Job
              </Button>
            </form>
          )}
        </Card>

        <Card className="space-y-4 xl:col-span-7">
          <CardHeader
            title={`Ingestion Jobs (${jobs.length}) & Failures (${failures.length})`}
            subtitle="Missing provider credentials honestly log failed jobs without fabricated scenes"
            icon={AlertTriangle}
          />
          {!canCreateJobs ? (
            <EmptyState
              icon={Database}
              title="Protected job ledger"
              description="Authenticated researcher/admin session required to inspect ingestion jobs and failure logs."
              compact
            />
          ) : jobs.length === 0 ? (
            <EmptyState
              icon={Satellite}
              title="No ingestion jobs yet"
              description="Queue a job from the form to test bbox validation, deduplication, and credential checks."
              compact
            />
          ) : (
            <div className="overflow-x-auto rounded-md border border-ocean-700">
              <table className="w-full min-w-[600px] border-collapse text-left text-xs">
                <thead>
                  <tr className="border-b border-ocean-700 bg-ocean-900 text-[10px] font-semibold tracking-wider text-ice-300 uppercase">
                    <th className="px-3 py-2">Source</th>
                    <th className="px-3 py-2">Status</th>
                    <th className="px-3 py-2">Attempts</th>
                    <th className="px-3 py-2">Detail / Error</th>
                    <th className="px-3 py-2">Action</th>
                  </tr>
                </thead>
                <tbody className="divide-y divide-ocean-700/70">
                  {jobs.map((job) => (
                    <tr key={job.id} className="hover:bg-ocean-800/50">
                      <td className="px-3 py-2 font-mono text-[11px] text-cyan-300">{job.source_id}</td>
                      <td className="px-3 py-2">
                        <Badge variant={job.status === 'failed' ? 'danger' : 'teal'}>
                          {job.status}
                        </Badge>
                      </td>
                      <td className="px-3 py-2 font-mono text-[11px] tabular-nums text-ice-300">
                        {job.attempt_count}/{job.max_attempts}
                      </td>
                      <td className="px-3 py-2 text-[11px] text-ice-300">
                        {job.error_message || job.note || '—'}
                      </td>
                      <td className="px-3 py-2">
                        {canRetryJobs && job.status === 'failed' && job.attempt_count < job.max_attempts ? (
                          <Button variant="secondary" size="sm" onClick={() => handleRetryJob(job.id)}>
                            Retry
                          </Button>
                        ) : (
                          <span className="text-[10px] text-ice-400">—</span>
                        )}
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          )}
        </Card>
      </div>

      {/* AI Model Orchestration Audit */}
      <Card className="space-y-4">
        <CardHeader
          title="AI Model Orchestration & Checkpoint Audit"
          subtitle={
            inventory
              ? `Device: ${inventory.device} · Present: ${inventory.models_present}/${inventory.models_expected} · Lazy load: ${inventory.lazy_load_enabled ? 'on' : 'off'}`
              : 'Real-time checkpoint presence and runtime status'
          }
          icon={Cpu}
          action={
            <Toggle
              checked={verifySha}
              onChange={(val) => setVerifySha(val)}
              label="Verify SHA-256"
              description="Hash local weights"
            />
          }
        />

        {probeResult ? (
          <div className="rounded-md border border-cyan-500/35 bg-cyan-500/10 px-3.5 py-2.5 text-xs text-ice-100">
            Probe result for <code className="font-mono text-cyan-300">{probeResult.model_key}</code>: status{' '}
            <span className="font-semibold">{probeResult.status}</span>
            {probeResult.detail ? ` — ${probeResult.detail}` : ''}
          </div>
        ) : null}

        <div className="overflow-x-auto rounded-md border border-ocean-700">
          <table className="w-full min-w-[780px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-ocean-700 bg-ocean-900 text-[10px] font-semibold tracking-wider text-ice-300 uppercase">
                <th className="px-3 py-2.5">Module / Model</th>
                <th className="px-3 py-2.5">Input Format</th>
                <th className="px-3 py-2.5">Checkpoint</th>
                <th className="px-3 py-2.5">Runtime</th>
                <th className="px-3 py-2.5">SHA-256</th>
                {isAdmin ? <th className="px-3 py-2.5">Probe</th> : null}
              </tr>
            </thead>
            <tbody className="divide-y divide-ocean-700/70">
              {(inventory?.models || []).map((m) => (
                <tr key={m.key} className="hover:bg-ocean-800/50">
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-ice-100">
                      M{m.module}: {m.name}
                    </div>
                    <div className="text-[10px] text-ice-400">{m.architecture}</div>
                    <div className="mt-0.5 text-[10px] text-ice-300">{m.class_mapping_note}</div>
                  </td>
                  <td className="px-3 py-2.5 text-[11px] text-ice-300">{m.input_format}</td>
                  <td className="px-3 py-2.5">
                    <Badge variant={m.checkpoint_present ? 'teal' : 'amber'}>
                      {m.checkpoint_present ? 'Present' : 'Missing'}
                    </Badge>
                    <div className="mt-1 font-mono text-[10px] text-ice-400">{m.checkpoint_path}</div>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-ice-200">{m.runtime_status}</td>
                  <td className="px-3 py-2.5 font-mono text-[10px] text-ice-300">
                    {m.verified_sha256 ? (
                      <span className={m.sha256_matches_historical ? 'text-teal-300' : 'text-red-300'}>
                        {m.sha256_matches_historical ? 'MATCH' : 'MISMATCH'}
                      </span>
                    ) : (
                      'Not hashed'
                    )}
                  </td>
                  {isAdmin ? (
                    <td className="px-3 py-2.5">
                      <Button variant="secondary" size="sm" onClick={() => handleProbeModel(m.key)}>
                        Probe
                      </Button>
                    </td>
                  ) : null}
                </tr>
              ))}
              {inventory?.coral_disease_module_9 ? (
                <tr className="bg-amber-500/5">
                  <td className="px-3 py-2.5">
                    <div className="font-medium text-amber-200">M9: General Coral Disease Detection</div>
                    <div className="mt-0.5 text-[10px] text-amber-100/80">
                      {inventory.coral_disease_module_9.note}
                    </div>
                  </td>
                  <td className="px-3 py-2.5 text-[11px] text-ice-300">Underwater RGB</td>
                  <td className="px-3 py-2.5">
                    <Badge variant="amber">
                      {inventory.coral_disease_module_9.assets_present ? 'Assets Unverified' : 'Not Selected'}
                    </Badge>
                  </td>
                  <td className="px-3 py-2.5 font-mono text-[11px] text-amber-200">
                    {inventory.coral_disease_module_9.status}
                  </td>
                  <td className="px-3 py-2.5 text-[10px] text-ice-400">N/A</td>
                  {isAdmin ? <td className="px-3 py-2.5 text-[10px] text-ice-400">—</td> : null}
                </tr>
              ) : null}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

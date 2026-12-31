import { useCallback, useEffect, useMemo, useState } from 'react';
import { Link } from 'react-router-dom';
import {
  AlertTriangle,
  ArrowRight,
  CheckCircle2,
  FilePlus2,
  Radar,
  RefreshCw,
  ShieldAlert,
} from 'lucide-react';
import { env } from '../config/env.js';
import { usePageMeta } from '../hooks/index.js';
import { PageHeader } from '../components/ui/PageHeader.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { intelligenceService } from '../services/intelligenceService.js';

const VALID_MODULES = new Set([
  'marine_debris',
  'oil_spill',
  'hab',
  'coral_reef',
  'coral_bleaching',
  'marine_animals',
  'vessel_monitoring',
  'illegal_fishing',
  'weather',
]);

const DEFAULT_EVIDENCE_TEMPLATE = JSON.stringify(
  [
    {
      module: 'coral_bleaching',
      model_name: 'BioCLIP 2.5 ViT-H/14 + ReefNet LoRA',
      prediction: null,
      confidence: null,
      location: null,
      observed_at: null,
      validation_status: 'unverified',
      known_limitations: ['Binary hard-coral bleaching classification requires field verification.'],
      missing_information: [
        'Paste actual prediction output, timestamps, coordinates, and CRS if available.',
      ],
    },
  ],
  null,
  2
);

function getGeminiBadge(health, isLoading, backendUnreachable) {
  if (isLoading) return { variant: 'neutral', label: 'Checking backend…' };
  if (backendUnreachable) return { variant: 'red', label: 'Backend unreachable' };
  if (!health) return { variant: 'neutral', label: 'Status unknown' };
  if (!health.api_key_configured) return { variant: 'amber', label: 'Gemini key missing on backend' };
  switch (health.status) {
    case 'provider_reachable':
      return { variant: 'teal', label: 'Gemini reachable' };
    case 'provider_auth_failed':
      return { variant: 'red', label: 'Gemini auth failed' };
    case 'provider_temporarily_unavailable':
      return { variant: 'amber', label: 'Gemini temporarily unavailable' };
    case 'configured':
    default:
      return { variant: 'teal', label: 'Gemini configured (backend)' };
  }
}

function validateEvidenceJson(rawText) {
  let parsed;
  try {
    parsed = JSON.parse(rawText);
  } catch (exc) {
    return { valid: false, error: `Invalid JSON syntax: ${exc.message}`, items: [], warnings: [] };
  }
  if (!Array.isArray(parsed)) {
    return {
      valid: false,
      error: 'Evidence must be a JSON array of evidence objects (use [] if no evidence is attached).',
      items: [],
      warnings: [],
    };
  }
  const warnings = [];
  for (let i = 0; i < parsed.length; i += 1) {
    const item = parsed[i];
    if (!item || typeof item !== 'object' || Array.isArray(item)) {
      return {
        valid: false,
        error: `evidence[${i}] must be a JSON object.`,
        items: [],
        warnings: [],
      };
    }
    if (!VALID_MODULES.has(item.module)) {
      return {
        valid: false,
        error: `evidence[${i}].module must be one of: ${Array.from(VALID_MODULES).join(', ')}.`,
        items: [],
        warnings: [],
      };
    }
    if (item.location === null || item.location === undefined) {
      warnings.push(`evidence[${i}]: location is null (will be flagged as missing — not fabricated).`);
    } else if (
      typeof item.location !== 'object' ||
      typeof item.location.latitude !== 'number' ||
      typeof item.location.longitude !== 'number'
    ) {
      return {
        valid: false,
        error: `evidence[${i}].location must be null or { "latitude": number, "longitude": number, "crs": "EPSG:4326" }.`,
        items: [],
        warnings: [],
      };
    }
    if (!item.observed_at && !item.acquired_at) {
      warnings.push(`evidence[${i}]: observation timestamp missing.`);
    }
    if (item.validation_status !== 'field_verified') {
      warnings.push(`evidence[${i}]: validation_status is "${item.validation_status || 'unverified'}" (AI prediction, not verified incident).`);
    }
  }
  return { valid: true, error: null, items: parsed, warnings };
}

function moduleBadgeVariant(status) {
  if (status === 'loaded' || status === 'configured' || status === 'available') return 'teal';
  if (status === 'snapshot_available') return 'cyan';
  return 'amber';
}

export default function EnvironmentalIntelligencePage() {
  usePageMeta('Environmental Intelligence');

  const [modules, setModules] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [health, setHealth] = useState(null);
  const [loadingStatus, setLoadingStatus] = useState(true);
  const [backendUnreachable, setBackendUnreachable] = useState(false);

  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [locationVisibility, setLocationVisibility] = useState('restricted');
  const [linkageAttestation, setLinkageAttestation] = useState('');
  const [actionToken, setActionToken] = useState('');
  const [evidenceJson, setEvidenceJson] = useState(DEFAULT_EVIDENCE_TEMPLATE);

  const [busy, setBusy] = useState(false);
  const [retryingIncidentId, setRetryingIncidentId] = useState(null);
  const [lastIncident, setLastIncident] = useState(null);
  const [lastReport, setLastReport] = useState(null);
  const [notice, setNotice] = useState('');
  const [error, setError] = useState('');

  const evidenceCheck = useMemo(() => validateEvidenceJson(evidenceJson), [evidenceJson]);

  const getLocationInput = () => {
    if (!latitude.trim() && !longitude.trim()) return null;
    if (!latitude.trim() || !longitude.trim()) throw new Error('Enter both latitude and longitude, or leave both blank.');
    const lat = Number(latitude);
    const lon = Number(longitude);
    if (!Number.isFinite(lat) || lat < -90 || lat > 90 || !Number.isFinite(lon) || lon < -180 || lon > 180) {
      throw new Error('Location must use valid latitude (−90 to 90) and longitude (−180 to 180).');
    }
    return { latitude: lat, longitude: lon, crs: 'EPSG:4326', location_source: 'user_selected', visibility: locationVisibility, verification_status: 'unverified' };
  };

  const refresh = useCallback(async () => {
    setLoadingStatus(true);
    try {
      // Health and module readiness must remain visible if MongoDB alone is
      // unavailable. A single rejected Promise.all hid Gemini/backend status
      // behind the incident-list 503.
      const [moduleResult, incidentResult, healthResult] = await Promise.allSettled([
        intelligenceService.getModules(),
        intelligenceService.listIncidents(),
        intelligenceService.getHealth(),
      ]);
      const errors = [];
      if (moduleResult.status === 'fulfilled') setModules(moduleResult.value.modules || []);
      else errors.push(moduleResult.reason);
      if (incidentResult.status === 'fulfilled') setIncidents(incidentResult.value.incidents || []);
      else errors.push(incidentResult.reason);
      if (healthResult.status === 'fulfilled') {
        setHealth(healthResult.value);
        setBackendUnreachable(false);
      } else {
        setHealth(null);
        setBackendUnreachable(!healthResult.reason?.status);
        errors.push(healthResult.reason);
      }
      const uniqueMessages = [...new Set(errors.map((err) => err?.message).filter(Boolean))];
      setError(uniqueMessages.join(' '));
    } finally {
      setLoadingStatus(false);
    }
  }, []);

  useEffect(() => {
    refresh();
  }, [refresh]);

  const handleSaveIncidentOnly = async () => {
    if (!title.trim() || title.trim().length < 3) {
      setError('Incident title must be at least 3 characters.');
      return;
    }
    if (!evidenceCheck.valid) {
      setError(evidenceCheck.error);
      return;
    }
    let location;
    try { location = getLocationInput(); } catch (exc) { setError(exc.message); return; }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const created = await intelligenceService.createIncident({
        title: title.trim(),
        description: description.trim(),
        evidence: evidenceCheck.items,
        location,
        linkage_attestation: linkageAttestation.trim() || null,
        input_source: 'user_supplied_model_response',
      });
      setLastIncident(created);
      setLastReport(null);
      setNotice(
        `Incident saved to ${health?.storage_backend || 'backend'} with ID ${created.id}. ` +
          'Evidence remains unverified until a reviewer confirms it.'
      );
      await refresh();
    } catch (err) {
      setError(err.message || 'Incident creation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleCreateAndGenerate = async (event) => {
    event.preventDefault();
    if (!evidenceCheck.valid) {
      setError(evidenceCheck.error);
      return;
    }
    let location;
    try { location = getLocationInput(); } catch (exc) { setError(exc.message); return; }
    setBusy(true);
    setError('');
    setNotice('');
    let createdIncident = null;
    try {
      createdIncident = await intelligenceService.createIncident({
        title: title.trim(),
        description: description.trim(),
        evidence: evidenceCheck.items,
        location,
        linkage_attestation: linkageAttestation.trim() || null,
        input_source: 'user_supplied_model_response',
      });
      setLastIncident(createdIncident);
      if (!actionToken.trim()) {
        setNotice(
          `Incident ${createdIncident.id} saved. Provide the backend action token to generate the Gemini draft report.`
        );
        await refresh();
        return;
      }
      const report = await intelligenceService.generateReport(createdIncident.id, actionToken);
      setLastReport(report);
      setNotice(
        `Incident ${createdIncident.id} and draft report ${report.id} created (version ${report.version}). ` +
          'Review it in the AI Report Center.'
      );
      await refresh();
    } catch (err) {
      if (createdIncident) {
        setNotice(
          `Incident ${createdIncident.id} was saved, so you do not need to recreate it. Retry report generation below once the error is resolved.`
        );
        await refresh();
      }
      setError(err.message || 'Incident creation or Gemini report generation failed.');
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateForExisting = async (incidentId) => {
    if (!actionToken.trim()) {
      setError('Enter the backend action token (INTELLIGENCE_API_TOKEN) to generate a Gemini report.');
      return;
    }
    setRetryingIncidentId(incidentId);
    setError('');
    setNotice('');
    try {
      const report = await intelligenceService.generateReport(incidentId, actionToken);
      setLastReport(report);
      setNotice(
        `Draft report ${report.id} generated for incident ${incidentId} using ${report.report?.provider?.model || 'Gemini'}.`
      );
      await refresh();
    } catch (err) {
      setError(err.message || 'Report generation failed.');
    } finally {
      setRetryingIncidentId(null);
    }
  };

  const geminiBadge = getGeminiBadge(health, loadingStatus, backendUnreachable);

  return (
    <div className="space-y-5">
      <PageHeader
        category="Environmental Intelligence"
        title="Environmental Intelligence"
        description="Inspect backend model readiness, preserve real model outputs as unverified evidence in MongoDB Atlas, and generate cautious Gemini-assisted draft reports."
        statusBadge={<Badge variant={geminiBadge.variant}>{geminiBadge.label}</Badge>}
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={refresh}
            disabled={loadingStatus}
          >
            {loadingStatus ? 'Refreshing…' : 'Refresh Status'}
          </Button>
        }
      />

      {/* Live backend & provider capability bar */}
      <div className="grid gap-2.5 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/75 px-3 py-2 text-xs">
          <div className="text-[10px] tracking-wider text-ice-400 uppercase">Backend API</div>
          <div className="mt-0.5 truncate font-mono text-ice-100">
            {env.apiBaseUrl || 'Unconfigured'}
          </div>
          <div className="mt-0.5 text-[11px]">
            {loadingStatus ? (
              <span className="text-ice-400">Checking…</span>
            ) : backendUnreachable ? (
              <span className="text-red-300">Unreachable</span>
            ) : (
              <span className="text-teal-300">Connected</span>
            )}
          </div>
        </div>
        <div className="rounded-md border border-ocean-700 bg-ocean-900/75 px-3 py-2 text-xs">
          <div className="text-[10px] tracking-wider text-ice-400 uppercase">Gemini Provider</div>
          <div className="mt-0.5 truncate font-mono text-ice-100">
            {health?.model || 'Backend-managed'}
          </div>
          <div className="mt-0.5 text-[11px] text-ice-300">
            {backendUnreachable
              ? 'Status unavailable while backend is offline'
              : health?.api_key_configured
                ? `Key configured · ${health.provider_status || 'ready'}`
                : health
                  ? 'GEMINI_API_KEY missing on backend'
                  : 'Checking…'}
          </div>
        </div>
        <div className="rounded-md border border-ocean-700 bg-ocean-900/75 px-3 py-2 text-xs">
          <div className="text-[10px] tracking-wider text-ice-400 uppercase">Storage Backend</div>
          <div className="mt-0.5 font-mono text-ice-100">
            {health?.storage_backend || 'Unknown'}
          </div>
          <div className="mt-0.5 text-[11px] text-ice-300">
            {health ? (health.mongodb_configured ? 'MongoDB URI configured' : 'MongoDB URI missing') : '—'}
          </div>
        </div>
        <div className="rounded-md border border-ocean-700 bg-ocean-900/75 px-3 py-2 text-xs">
          <div className="text-[10px] tracking-wider text-ice-400 uppercase">Action Token</div>
          <div className="mt-0.5 font-mono text-ice-100">
            {health
              ? health.action_token_configured
                ? 'Configured on backend'
                : 'Not set on backend'
              : '—'}
          </div>
          <div className="mt-0.5 text-[11px] text-ice-300">
            Never stored in browser localStorage
          </div>
        </div>
      </div>

      {error && (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-100"
        >
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-300" />
          <div className="space-y-1">
            <div>{error}</div>
            {backendUnreachable && (
              <div className="text-xs text-red-200/80">
                Verify FastAPI is running on <code className="font-mono">{env.apiBaseUrl}</code> and
                allows <code className="font-mono">{typeof window !== 'undefined' ? window.location.origin : 'http://localhost:5173'}</code> in CORS_ORIGINS.
              </div>
            )}
          </div>
        </div>
      )}

      {notice && (
        <div
          role="status"
          className="flex flex-wrap items-center justify-between gap-3 rounded-md border border-teal-500/35 bg-teal-500/10 p-3 text-sm text-teal-100"
        >
          <div className="flex items-start gap-2">
            <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-300" />
            <span>{notice}</span>
          </div>
          {lastReport?.id && (
            <Link
              to={`/ai-report-center?reportId=${encodeURIComponent(lastReport.id)}`}
              className="inline-flex shrink-0 items-center gap-1 rounded border border-teal-400/50 bg-teal-500/15 px-3 py-1 text-xs font-medium text-teal-200 hover:bg-teal-500/25"
            >
              Open in AI Report Center <ArrowRight className="h-3.5 w-3.5" />
            </Link>
          )}
        </div>
      )}

      {health?.last_provider_error && (
        <div className="rounded-md border border-amber-500/30 bg-amber-500/8 px-3 py-2 text-xs text-amber-100">
          Last Gemini provider status ({health.last_provider_check_at?.slice(0, 19).replace('T', ' ')} UTC):{' '}
          {health.last_provider_error}
        </div>
      )}

      <div className="grid gap-4 xl:grid-cols-[1.05fr_0.95fr]">
        <Card>
          <CardHeader
            icon={Radar}
            title="Available AI and data modules"
            subtitle="Module readiness is separate from prediction accuracy or environmental confirmation."
          />
          <div className="mt-4 grid gap-2 sm:grid-cols-2">
            {modules.length > 0 ? (
              modules.map((item) => (
                <div
                  key={item.module}
                  className="rounded-md border border-ocean-700 bg-ocean-900/70 p-3"
                >
                  <div className="flex items-center justify-between gap-2">
                    <strong className="text-xs text-ice-100">{item.name}</strong>
                    <Badge variant={moduleBadgeVariant(item.status)}>{item.status}</Badge>
                  </div>
                  <p className="mt-1 text-[11px] text-ice-300">{item.model}</p>
                  {item.checkpoint && (
                    <p className="mt-0.5 truncate font-mono text-[10px] text-ice-400">
                      {item.checkpoint}
                    </p>
                  )}
                  <p className="mt-1 text-[11px] text-amber-200">{item.limitations}</p>
                </div>
              ))
            ) : (
              <p className="col-span-2 text-xs text-ice-400">
                {loadingStatus
                  ? 'Loading module readiness from FastAPI…'
                  : 'Module readiness unavailable while the backend cannot be reached.'}
              </p>
            )}
          </div>
          <p className="mt-3 text-[11px] text-ice-400">
            Evidence supplied below is preserved verbatim with timestamps, coordinates, CRS, and
            limitations. Missing facts remain null.
          </p>
        </Card>

        <Card>
          <CardHeader
            icon={FilePlus2}
            title="Create incident and draft report"
            subtitle="Paste actual model outputs; never invent missing coordinates, dates, or damage claims."
          />
          <form className="mt-4 space-y-3" onSubmit={handleCreateAndGenerate}>
            <label className="block text-xs text-ice-300">
              Incident title
              <input
                required
                minLength={3}
                maxLength={180}
                value={title}
                onChange={(e) => setTitle(e.target.value)}
                placeholder="e.g., Coastal coral bleaching observation (unverified)"
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100"
              />
            </label>
            <label className="block text-xs text-ice-300">
              Incident context (treated as unverified user context)
              <textarea
                value={description}
                maxLength={8000}
                onChange={(e) => setDescription(e.target.value)}
                rows={3}
                placeholder="Describe source imagery/context without inventing coordinates or legal claims."
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100"
              />
            </label>
            <fieldset className="rounded border border-ocean-700 bg-ocean-950/50 p-3">
              <legend className="px-1 text-xs font-semibold text-ice-200">Observation location (optional)</legend>
              <p className="mb-2 text-[11px] text-ice-400">Enter coordinates selected or confirmed by the user. Device GPS and image metadata are not read by this form. Coordinates remain unverified.</p>
              <div className="grid gap-2 sm:grid-cols-3">
                <label className="text-xs text-ice-300">Latitude
                  <input type="number" min="-90" max="90" step="any" value={latitude} onChange={(e) => setLatitude(e.target.value)} placeholder="−90 to 90" className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-2 text-xs text-ice-100" />
                </label>
                <label className="text-xs text-ice-300">Longitude
                  <input type="number" min="-180" max="180" step="any" value={longitude} onChange={(e) => setLongitude(e.target.value)} placeholder="−180 to 180" className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-2 text-xs text-ice-100" />
                </label>
                <label className="text-xs text-ice-300">Map visibility
                  <select value={locationVisibility} onChange={(e) => setLocationVisibility(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-2 text-xs text-ice-100">
                    <option value="restricted">Restricted (default)</option>
                    <option value="public">Public map location</option>
                  </select>
                </label>
              </div>
            </fieldset>
            <label className="block text-xs text-ice-300">
              Backend action token (ephemeral, required for Gemini report generation)
              <input
                type="password"
                autoComplete="off"
                value={actionToken}
                onChange={(e) => setActionToken(e.target.value)}
                placeholder="INTELLIGENCE_API_TOKEN (kept in memory only)"
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
              />
            </label>
            <div>
              <div className="flex items-center justify-between gap-2 text-xs text-ice-300">
                <span>Evidence JSON array</span>
                <Badge variant={evidenceCheck.valid ? 'teal' : 'red'} size="sm">
                  {evidenceCheck.valid
                    ? `${evidenceCheck.items.length} record${evidenceCheck.items.length === 1 ? '' : 's'} valid`
                    : 'Invalid JSON'}
                </Badge>
              </div>
              <textarea
                value={evidenceJson}
                onChange={(e) => setEvidenceJson(e.target.value)}
                rows={10}
                spellCheck="false"
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 font-mono text-[11px] text-ice-100"
              />
              {!evidenceCheck.valid && (
                <p className="mt-1 text-[11px] text-red-300">{evidenceCheck.error}</p>
              )}
              {evidenceCheck.valid && evidenceCheck.warnings.length > 0 && (
                <div className="mt-1.5 space-y-0.5 rounded border border-amber-500/25 bg-amber-500/5 p-2 text-[11px] text-amber-200">
                  {evidenceCheck.warnings.map((w, idx) => (
                    <div key={idx}>• {w}</div>
                  ))}
                </div>
              )}
            </div>
            <label className="block text-xs text-ice-300">
              Shared incident context (required only when linking multiple evidence records)
              <textarea
                value={linkageAttestation}
                onChange={(e) => setLinkageAttestation(e.target.value)}
                maxLength={2000}
                rows={2}
                placeholder="Explain how multiple observations relate to the same incident."
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
              />
            </label>
            <div className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/5 p-2 text-[11px] text-amber-100">
              <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0" />
              AI outputs are unverified predictions, not confirmed environmental incidents.
              Gemini runs exclusively on the backend; the API key is never sent to this browser.
            </div>
            <div className="flex flex-wrap gap-2">
              <Button
                type="submit"
                icon={FilePlus2}
                disabled={busy || !evidenceCheck.valid || backendUnreachable}
              >
                {busy ? 'Saving & generating…' : 'Create incident & generate Gemini draft'}
              </Button>
              <Button
                type="button"
                variant="outline"
                onClick={handleSaveIncidentOnly}
                disabled={busy || !evidenceCheck.valid || backendUnreachable}
              >
                Save incident only
              </Button>
            </div>
          </form>

          {(lastIncident || lastReport) && (
            <div className="mt-4 space-y-1.5 rounded border border-ocean-700 bg-ocean-950/70 p-3 text-xs">
              {lastIncident && (
                <div>
                  <span className="text-ice-400">Incident ID: </span>
                  <span className="font-mono text-cyan-300">{lastIncident.id}</span>
                </div>
              )}
              {lastReport && (
                <div>
                  <span className="text-ice-400">Report ID: </span>
                  <span className="font-mono text-teal-300">{lastReport.id}</span>
                  {' · '}
                  <Link
                    to={`/ai-report-center?reportId=${encodeURIComponent(lastReport.id)}`}
                    className="text-cyan-300 underline"
                  >
                    Open Report Center
                  </Link>
                </div>
              )}
            </div>
          )}
        </Card>
      </div>

      <Card>
        <CardHeader
          title="Recent incidents"
          subtitle={`${incidents.length} persisted record${incidents.length === 1 ? '' : 's'} · storage: ${health?.storage_backend || 'checking'}`}
        />
        <div className="mt-3 space-y-2">
          {incidents.length ? (
            incidents.map((item) => (
              <div
                key={item.id}
                className="flex flex-wrap items-center justify-between gap-2 rounded border border-ocean-700 bg-ocean-900/50 px-3 py-2 text-xs"
              >
                <div className="min-w-0 flex-1">
                  <div className="truncate font-medium text-ice-100">{item.title}</div>
                  <div className="mt-0.5 font-mono text-[10px] text-ice-400">
                    {item.id} · {item.evidence_count ?? item.evidence_ids?.length ?? 0} evidence
                    {item.created_at ? ` · ${item.created_at.slice(0, 19).replace('T', ' ')} UTC` : ''}
                  </div>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <Badge variant={item.location_missing ? 'amber' : 'cyan'}>
                    {item.location_missing ? 'Location missing' : item.state}
                  </Badge>
                  <Button
                    variant="outline"
                    size="sm"
                    disabled={retryingIncidentId === item.id || busy}
                    onClick={() => handleGenerateForExisting(item.id)}
                  >
                    {retryingIncidentId === item.id ? 'Generating…' : 'Generate report'}
                  </Button>
                </div>
              </div>
            ))
          ) : (
            <p className="text-xs text-ice-400">
              {backendUnreachable
                ? 'Backend unreachable — incident list could not be loaded.'
                : 'No incident records saved yet.'}
            </p>
          )}
        </div>
      </Card>
    </div>
  );
}

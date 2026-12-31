import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Activity, CheckCircle2, Globe, LogOut, RotateCcw, Server, ShieldCheck, SlidersHorizontal, Terminal } from 'lucide-react';
import { env } from '../config/env.js';
import { MAP_BASEMAPS, MAP_BASIN_PRESETS, PLATFORM_MODULES, getModuleById } from '../config/modules.js';
import { useApiHealth, useLocalSettings, usePageMeta } from '../hooks/index.js';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { modelsOrchestrationService } from '../services/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorState,
  Input,
  PageHeader,
  ResponseViewer,
  Select,
  StatusIndicator,
  Toggle,
} from '../components/ui/index.js';

export default function SettingsPage() {
  const meta = getModuleById('settings');
  usePageMeta(meta.name);

  const { settings, updateSetting, resetSettings } = useLocalSettings();
  const health = useApiHealth(settings.healthProbePath);
  const { user, isAuthenticated, logout } = useIdentity();
  const [readiness, setReadiness] = useState(null);
  const [readinessError, setReadinessError] = useState(null);

  useEffect(() => {
    let active = true;
    modelsOrchestrationService
      .getReadiness()
      .then((res) => {
        if (active) setReadiness(res);
      })
      .catch((err) => {
        if (active) setReadinessError(err?.message || 'Readiness endpoint unavailable.');
      });
    return () => {
      active = false;
    };
  }, []);

  const handleProbeSubmit = (e) => {
    e.preventDefault();
    updateSetting('healthProbePath', health.probePath);
    health.runProbe();
  };

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description={meta.description}
        statusBadge={<Badge variant="cyan">Local Configuration</Badge>}
        actions={
          <Button variant="secondary" size="sm" icon={RotateCcw} onClick={resetSettings}>
            Reset Preferences
          </Button>
        }
      />

      {/* Account & Security + Platform Readiness */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="space-y-4 xl:col-span-6">
          <CardHeader
            title="Account & Security"
            subtitle="Active session, role permissions, and verification status"
            icon={ShieldCheck}
            action={
              <StatusIndicator
                status={isAuthenticated ? 'ready' : 'pending-config'}
                label={isAuthenticated ? 'Signed In' : 'Guest'}
              />
            }
          />
          {isAuthenticated && user ? (
            <div className="space-y-3 text-xs">
              <div className="space-y-2 rounded-md border border-ocean-700 bg-ocean-900 p-3.5">
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ice-400">Account</span>
                  <span className="font-mono text-ice-100">{user.email}</span>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ice-400">Role</span>
                  <Badge variant="cyan">{String(user.role || '').replaceAll('_', ' ')}</Badge>
                </div>
                <div className="flex items-center justify-between gap-2">
                  <span className="text-ice-400">Email Verified</span>
                  <Badge variant={user.email_verified ? 'teal' : 'amber'}>
                    {user.email_verified ? 'Verified' : 'Unverified'}
                  </Badge>
                </div>
              </div>
              <div className="flex flex-wrap gap-2">
                <Link
                  to="/portal"
                  className="rounded-md border border-ocean-600 bg-ocean-900 px-3 py-1.5 font-medium text-ice-100 hover:border-cyan-400"
                >
                  Open Portal
                </Link>
                <Link
                  to="/password-reset"
                  className="rounded-md border border-ocean-600 bg-ocean-900 px-3 py-1.5 font-medium text-ice-200 hover:border-cyan-400"
                >
                  Reset Password
                </Link>
                <Button variant="secondary" size="sm" icon={LogOut} onClick={logout}>
                  Sign Out
                </Button>
              </div>
            </div>
          ) : (
            <div className="space-y-3 text-xs text-ice-300">
              <p>You are browsing as a guest. Sign in to manage incidents, saved MarineGuide chats, and portal settings.</p>
              <div className="flex flex-wrap gap-2">
                <Link
                  to="/login"
                  className="rounded-md border border-cyan-500/50 bg-cyan-500/15 px-3 py-1.5 font-medium text-cyan-200 hover:bg-cyan-500/25"
                >
                  Sign In
                </Link>
                <Link
                  to="/register/public"
                  className="rounded-md border border-ocean-600 bg-ocean-900 px-3 py-1.5 font-medium text-ice-200 hover:border-cyan-400"
                >
                  Register
                </Link>
              </div>
            </div>
          )}
        </Card>

        <Card className="space-y-4 xl:col-span-6">
          <CardHeader
            title="Platform Service Readiness"
            subtitle="Live flags from GET /api/v1/models/readiness"
            icon={Activity}
          />
          {readinessError ? (
            <ErrorState title="Readiness check unavailable" message={readinessError} compact />
          ) : !readiness ? (
            <p className="text-xs text-ice-400">Checking backend service readiness…</p>
          ) : (
            <div className="grid grid-cols-2 gap-2.5 text-xs">
              {Object.entries(readiness.external_services || {}).map(([key, info]) => {
                const ok =
                  key === 'rate_limiter'
                    ? info?.active_backend === 'mongodb' || info?.backend === 'mongodb'
                    : key === 'reverse_geocode'
                      ? Boolean(info?.status && !['not_configured', 'credentials_required'].includes(info.status))
                      : Boolean(info?.configured);
                const label =
                  key === 'rate_limiter'
                    ? `${info?.active_backend || 'memory'} (${info?.configured_mode || 'auto'})`
                    : key === 'reverse_geocode'
                      ? info?.status || 'not_configured'
                      : ok
                        ? 'Configured'
                        : 'Missing env';
                return (
                  <div key={key} className="rounded border border-ocean-700 bg-ocean-900 px-2.5 py-2">
                    <div className="font-mono text-[10px] text-ice-400 uppercase">{key.replaceAll('_', ' ')}</div>
                    <div className="mt-1">
                      <StatusIndicator status={ok ? 'ready' : 'pending-config'} label={label} />
                    </div>
                  </div>
                );
              })}
            </div>
          )}
        </Card>
      </div>

      {/* Environment & FastAPI Client Configuration */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="space-y-4 xl:col-span-6">
          <CardHeader
            title="Runtime API Environment"
            subtitle="Read from Vite environment variables (.env)"
            icon={Server}
            action={
              <StatusIndicator
                status={env.isApiBaseConfigured ? 'ready' : 'pending-config'}
                label={env.isApiBaseConfigured ? 'Base URL Set' : 'Unset'}
              />
            }
          />

          <div className="space-y-3 rounded-md border border-ocean-700 bg-ocean-900 p-3.5 text-xs">
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ocean-700/70 pb-2.5">
              <span className="font-mono text-ice-300">VITE_API_BASE_URL</span>
              <span className="font-mono text-cyan-300">
                {env.isApiBaseConfigured ? env.apiBaseUrl : '(not configured)'}
              </span>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ocean-700/70 pb-2.5">
              <span className="font-mono text-ice-300">VITE_APP_ENV</span>
              <span className="font-mono text-ice-100">{env.appEnv}</span>
            </div>
            <div className="flex flex-wrap items-center justify-between gap-2">
              <span className="font-mono text-ice-300">VITE_API_TIMEOUT_MS</span>
              <span className="font-mono text-ice-100 tabular-nums">{env.apiTimeoutMs} ms</span>
            </div>
          </div>

          <p className="text-xs leading-relaxed text-ice-300">
            Copy <code className="rounded bg-ocean-900 px-1 py-0.5 font-mono text-cyan-300">.env.example</code>{' '}
            to <code className="rounded bg-ocean-900 px-1 py-0.5 font-mono text-cyan-300">.env</code>, set{' '}
            <code className="rounded bg-ocean-900 px-1 py-0.5 font-mono text-cyan-300">VITE_API_BASE_URL</code>, and
            restart the Vite dev server to apply changes.
          </p>
        </Card>

        <Card className="space-y-4 xl:col-span-6">
          <CardHeader
            title="Backend Health Check"
            subtitle="Defaults to the verified GET /api/health endpoint (editable for custom GET paths)"
            icon={Terminal}
          />

          <form onSubmit={handleProbeSubmit} className="space-y-3.5">
            <Input
              id="probe-path"
              label="FastAPI Health / GET Path"
              placeholder="/api/health"
              value={health.probePath}
              onChange={(e) => health.setProbePath(e.target.value)}
              hint="Calls the configured VITE_API_BASE_URL + path using GET. Requires FastAPI CORS access."
            />
            <div className="flex items-center gap-2">
              <Button type="submit" variant="primary" size="sm" disabled={health.isChecking}>
                {health.isChecking ? 'Testing…' : 'Check /api/health'}
              </Button>
            </div>
          </form>

          {health.result ? (
            <div className="space-y-3">
              <div className="flex items-start gap-2.5 rounded-md border border-teal-500/35 bg-teal-500/8 px-3.5 py-3 text-xs">
                <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0 text-teal-400" />
                <div className="min-w-0 space-y-1">
                  <div className="font-medium text-teal-300">
                    HTTP {health.result.status} {health.result.statusText} ({health.result.latencyMs} ms)
                  </div>
                  <div className="truncate font-mono text-[11px] text-ice-300">{health.result.url}</div>
                  <div className="text-[11px] text-ice-400">
                    Content-Type: {health.result.contentType}
                  </div>
                </div>
              </div>
              {health.result.data !== null && health.result.data !== undefined ? (
                <ResponseViewer
                  data={health.result.data}
                  title="Health Endpoint Response"
                />
              ) : null}
            </div>
          ) : null}

          {health.error ? (
            <ErrorState
              title="Connectivity check did not complete"
              message={health.error.message}
              code={health.error.code}
              status={health.error.status}
              compact
            />
          ) : null}
        </Card>
      </div>

      {/* Map & Scientific Display Preferences */}
      <Card className="space-y-5">
        <CardHeader
          title="Map & Display Preferences"
          subtitle="Stored locally in browser localStorage"
          icon={SlidersHorizontal}
        />

        <div className="grid grid-cols-1 gap-4 md:grid-cols-2 lg:grid-cols-3">
          <Select
            id="default-basin"
            label="Default Ocean Basin"
            value={settings.defaultBasinId}
            onChange={(e) => updateSetting('defaultBasinId', e.target.value)}
            options={MAP_BASIN_PRESETS.map((b) => ({ value: b.id, label: b.label }))}
          />
          <Select
            id="default-basemap"
            label="Default Basemap Layer"
            value={settings.basemapId}
            onChange={(e) => updateSetting('basemapId', e.target.value)}
            options={MAP_BASEMAPS.map((bm) => ({ value: bm.id, label: bm.label }))}
          />
          <Select
            id="default-coord-fmt"
            label="Coordinate Display Format"
            value={settings.coordinateFormat}
            onChange={(e) => updateSetting('coordinateFormat', e.target.value)}
            options={[
              { value: 'decimal', label: 'Decimal Degrees (DD)' },
              { value: 'dms', label: 'Degrees Minutes Seconds (DMS)' },
            ]}
          />
          <Select
            id="default-speed-unit"
            label="Maritime Speed Unit"
            value={settings.speedUnit}
            onChange={(e) => updateSetting('speedUnit', e.target.value)}
            options={[
              { value: 'knots', label: 'Knots (kn)' },
              { value: 'kmh', label: 'Kilometers / hour (km/h)' },
              { value: 'ms', label: 'Meters / second (m/s)' },
            ]}
          />
          <Select
            id="default-temp-unit"
            label="Temperature Unit"
            value={settings.tempUnit}
            onChange={(e) => updateSetting('tempUnit', e.target.value)}
            options={[
              { value: 'celsius', label: 'Celsius (°C)' },
              { value: 'kelvin', label: 'Kelvin (K)' },
            ]}
          />
        </div>

        <div className="border-t border-ocean-700/70 pt-4">
          <Toggle
            checked={settings.showGraticule}
            onChange={(val) => updateSetting('showGraticule', val)}
            label="Show Coordinate Graticule by Default"
            description="Renders a 15° latitude/longitude reference grid over ocean map views."
          />
        </div>
      </Card>

      {/* Service Module Registry Table */}
      <Card className="space-y-4">
        <CardHeader
          title="Planned FastAPI Service Registry"
          subtitle="All unverified backend endpoints remain explicitly marked as pending configuration"
          icon={Globe}
        />

        <div className="overflow-x-auto rounded-md border border-ocean-700">
          <table className="w-full min-w-[680px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-ocean-700 bg-ocean-900 text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
                <th className="px-3.5 py-2.5">Module</th>
                <th className="px-3.5 py-2.5">Route</th>
                <th className="px-3.5 py-2.5">Service File</th>
                <th className="px-3.5 py-2.5">Integration State</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ocean-700/70">
              {PLATFORM_MODULES.map((mod) => (
                <tr key={mod.id} className="hover:bg-ocean-800/60">
                  <td className="px-3.5 py-2.5 font-medium text-ice-100">{mod.name}</td>
                  <td className="px-3.5 py-2.5 font-mono text-[11px] text-cyan-300">
                    {mod.route}
                  </td>
                  <td className="px-3.5 py-2.5 font-mono text-[11px] text-ice-300">
                    {mod.serviceKey ? `src/services/${mod.serviceKey}.js` : '—'}
                  </td>
                  <td className="px-3.5 py-2.5">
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
                          ? 'Local Only'
                          : mod.apiStatus === 'connected'
                            ? `Wired (${mod.analyzeEndpoint})`
                            : mod.analyzeEndpoint
                              ? `Status Only (${mod.analyzeEndpoint})`
                              : 'Pending Configuration'
                      }
                    />
                  </td>
                </tr>
              ))}
            </tbody>
          </table>
        </div>
      </Card>
    </div>
  );
}

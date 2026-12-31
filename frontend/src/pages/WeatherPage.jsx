import { useState } from 'react';
import { AlertTriangle, CloudLightning, RefreshCw } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { weatherService } from '../services/index.js';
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
  ResponseViewer,
  StatCard,
} from '../components/ui/index.js';

const COLUMNS = [
  { key: 'station', label: 'Station' },
  { key: 'station_code', label: 'Code', mono: true },
  { key: 'date', label: 'Date', mono: true },
  { key: 'overall_risk_level', label: 'Risk Level' },
  { key: 'day1_forecast', label: 'Today Forecast' },
  { key: 'day1_warning', label: 'Warning' },
];

export default function WeatherPage() {
  const meta = getModuleById('weather');
  usePageMeta(meta.name);

  const [stationId, setStationId] = useState('');
  const [stationName, setStationName] = useState('');

  const healthState = useAsyncState(() => weatherService.getHealth(), { immediate: false });
  const forecastState = useAsyncState(
    () =>
      weatherService.getForecast({
        station_id: stationId.trim() || undefined,
        station_name: stationName.trim() || undefined,
      }),
    { immediate: false }
  );

  const stations = Array.isArray(forecastState.data?.stations) ? forecastState.data.stations : [];
  const rows = stations.map((s, idx) => ({
    id: s.station_code || s.station || idx,
    station: s.station || '—',
    station_code: s.station_code || '—',
    date: s.date || '—',
    overall_risk_level: s.overall_risk_level || 'UNKNOWN',
    day1_forecast: s.forecast_days?.[0]?.forecast || '—',
    day1_warning: s.forecast_days?.[0]?.warning || 'None reported',
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description="India Meteorological Department (IMD) cityforecast wrapper and rule-based warning color classifier. No ML model checkpoint is used."
        statusBadge={
          <Badge variant={forecastState.data ? 'teal' : 'amber'}>
            {forecastState.data ? 'Live IMD Response' : 'IMD Auth Required'}
          </Badge>
        }
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={() => healthState.execute()}
            disabled={healthState.isLoading}
          >
            Check IMD Config
          </Button>
        }
      />

      <div className="flex items-start gap-2.5 rounded-md border border-amber-500/40 bg-amber-500/8 px-3.5 py-2.5 text-xs text-amber-100">
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
        <span>
          Live IMD requests require <code className="font-mono">IMD_JWT_TOKEN</code> and <code className="font-mono">IMD_API_KEY</code> in <code className="font-mono">ai_service/.env</code>, plus IP whitelisting by IMD (HTTP 403 occurs from unauthorized IPs). No live weather or cyclone tracks are fabricated when unavailable.
        </span>
      </div>

      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Credentials"
          value={
            healthState.data
              ? healthState.data.credentials_configured
                ? 'Configured'
                : 'Missing'
              : '—'
          }
          sublabel="IMD_JWT_TOKEN & IMD_API_KEY"
          icon={CloudLightning}
          accent="amber"
        />
        <StatCard
          label="Stations Returned"
          value={forecastState.data ? String(stations.length) : '—'}
          sublabel="From live IMD response"
          icon={CloudLightning}
          accent="cyan"
        />
        <StatCard
          label="Data Mode"
          value={forecastState.data?.data_mode || '—'}
          sublabel="Explicit live vs offline flag"
          icon={RefreshCw}
          accent="teal"
        />
        <StatCard
          label="Retrieved At"
          value={forecastState.data?.retrieved_at ? forecastState.data.retrieved_at.slice(0, 10) : '—'}
          sublabel="UTC timestamp"
          icon={RefreshCw}
          accent="slate"
        />
      </div>

      <Card className="space-y-4">
        <CardHeader
          title="Request Live IMD Forecast"
          subtitle="GET /api/v1/weather/forecast"
          icon={CloudLightning}
        />
        <form
          onSubmit={(e) => {
            e.preventDefault();
            forecastState.execute();
          }}
          className="grid grid-cols-1 gap-3 sm:grid-cols-3"
        >
          <Input
            id="imd-station-id"
            label="Station ID (optional)"
            placeholder="e.g. 43003"
            value={stationId}
            onChange={(e) => setStationId(e.target.value)}
          />
          <Input
            id="imd-station-name"
            label="Station Name Filter (optional)"
            placeholder="e.g. Mumbai"
            value={stationName}
            onChange={(e) => setStationName(e.target.value)}
          />
          <div className="flex items-end">
            <Button type="submit" variant="primary" size="sm" disabled={forecastState.isLoading}>
              {forecastState.isLoading ? 'Fetching…' : 'Fetch Live Forecast'}
            </Button>
          </div>
        </form>
      </Card>

      {healthState.data ? (
        <ResponseViewer data={healthState.data} title="IMD Module Health (/api/v1/weather/health)" />
      ) : null}

      <Card className="space-y-4">
        <CardHeader
          title="Parsed IMD Station Forecasts"
          subtitle="Rule-based risk mapping: green=LOW, yellow=MODERATE, orange=HIGH, red=SEVERE"
          icon={CloudLightning}
        />

        {forecastState.isLoading ? (
          <LoadingState compact title="Calling IMD API" />
        ) : forecastState.isError ? (
          <ErrorState
            title="Live IMD forecast unavailable"
            message={forecastState.error?.message}
            status={forecastState.error?.status}
            onRetry={() => forecastState.execute()}
            compact
          />
        ) : (
          <DataTable
            columns={COLUMNS}
            rows={rows}
            emptyContent={
              <EmptyState
                icon={CloudLightning}
                title="No live weather data fetched"
                description="Configure IMD credentials and IP authorization on the server to retrieve live station forecasts."
                compact
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

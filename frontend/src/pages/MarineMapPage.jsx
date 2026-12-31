import { useState } from 'react';
import { Compass, Database, Layers, Map, RefreshCw, Search } from 'lucide-react';
import { MAP_BASEMAPS, MAP_BASIN_PRESETS } from '../config/modules.js';
import { locationService, marineMapService } from '../services/index.js';
import { useAsyncState, useLocalSettings, usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  PageHeader,
  Select,
  Toggle,
} from '../components/ui/index.js';
import { MarineMapCanvas } from '../components/map/MarineMapCanvas.jsx';

const PLANNED_LAYERS = [
  { id: 'debris', label: 'Marine Debris Detections', color: '#22d3ee', service: 'debrisService' },
  { id: 'oil-spill', label: 'Oil Spill Slicks', color: '#f59e0b', service: 'oilSpillService' },
  { id: 'hab', label: 'HAB Anomalies', color: '#2dd4bf', service: 'habService' },
  { id: 'coral-reef', label: 'Coral Reef Zones', color: '#38bdf8', service: 'coralReefService' },
  { id: 'coral-bleaching', label: 'Coral Bleaching Risk', color: '#fb7185', service: 'coralBleachingService' },
  { id: 'marine-animals', label: 'Marine Animal Sightings', color: '#a78bfa', service: 'marineAnimalsService' },
  { id: 'vessels', label: 'Vessel Tracks (AIS/SAR)', color: '#94aec9', service: 'vesselsService' },
  { id: 'illegal-fishing', label: 'Illegal Fishing Alerts', color: '#f87171', service: 'illegalFishingService' },
  { id: 'weather', label: 'Cyclone & Weather Fields', color: '#60a5fa', service: 'weatherService' },
];

export default function MarineMapPage() {
  usePageMeta('Marine Intelligence Map');
  const { settings, updateSetting } = useLocalSettings();
  const [basinId, setBasinId] = useState(settings.defaultBasinId);
  const [enabledLayers, setEnabledLayers] = useState({
    vessels: true,
    'illegal-fishing': true,
  });
  const [nearbyLatitude, setNearbyLatitude] = useState('');
  const [nearbyLongitude, setNearbyLongitude] = useState('');
  const [nearbyRadius, setNearbyRadius] = useState('25');
  const [nearbyCategory, setNearbyCategory] = useState('all');
  const [nearbyStateFilter, setNearbyStateFilter] = useState('');

  const layerState = useAsyncState(() => marineMapService.listRecords({ basin: basinId }), {
    immediate: false,
  });
  const nearbyState = useAsyncState(
    (lat, lon, radius, category, state) =>
      locationService.searchPublicIncidentsGeojson({
        latitude: lat,
        longitude: lon,
        radiusKm: radius,
        category,
        state,
      }),
    { immediate: false }
  );
  const reverseGeoState = useAsyncState(
    (lat, lon) => locationService.reverseGeocode(lat, lon),
    { immediate: false }
  );
  const datasetsState = useAsyncState(() => locationService.listDatasets(), {
    immediate: false,
  });

  const toggleLayer = (id) => {
    setEnabledLayers((prev) => ({ ...prev, [id]: !prev[id] }));
  };

  const armedLayers = PLANNED_LAYERS.filter((layer) => enabledLayers[layer.id]);

  const mapMarkers = [];
  if (layerState.data) {
    if (enabledLayers.vessels && Array.isArray(layerState.data.vessels)) {
      layerState.data.vessels.forEach((v, idx) => {
        if (typeof v.latitude === 'number' && typeof v.longitude === 'number') {
          mapMarkers.push({
            id: `vessel-${v.event_id || idx}`,
            lat: v.latitude,
            lon: v.longitude,
            color: '#22d3ee',
            radius: 7,
            title: `${v.vessel_name || 'Unknown Vessel'} (GFW Snapshot)`,
            subtitle: `MMSI: ${v.mmsi || '—'} · Flag: ${v.flag || '—'}`,
            details: [
              { label: 'Event', value: v.event_type || '—' },
              { label: 'Avg Speed', value: typeof v.average_speed_knots === 'number' ? `${v.average_speed_knots.toFixed(2)} kn` : '—' },
              { label: 'Start', value: v.start ? v.start.slice(0, 10) : '—' },
              { label: 'Status', value: v.screening?.screening_status || '—' },
            ],
            note: 'Saved historical GFW snapshot (not live AIS).',
          });
        }
      });
    }
    if (enabledLayers['illegal-fishing'] && Array.isArray(layerState.data.assessments)) {
      layerState.data.assessments.forEach((a, idx) => {
        if (typeof a.latitude === 'number' && typeof a.longitude === 'number') {
          mapMarkers.push({
            id: `iuu-${a.mmsi || idx}`,
            lat: a.latitude,
            lon: a.longitude,
            color: '#f87171',
            radius: 9,
            title: `${a.vessel_name || 'Unknown'} — Screening`,
            subtitle: `MMSI: ${a.mmsi || '—'} · ${a.assessment || '—'}`,
            details: [
              { label: 'Indicators', value: Array.isArray(a.indicators) ? a.indicators.join(', ') : '—' },
              { label: 'Spatial', value: a.spatial_status || '—' },
            ],
            note: 'Preliminary screening only — illegal fishing NOT confirmed.',
          });
        }
      });
    }
  }
  for (const feature of nearbyState.data?.features || []) {
    const coordinates = feature.geometry?.coordinates;
    if (feature.geometry?.type !== 'Point' || !Array.isArray(coordinates) || coordinates.length !== 2) continue;
    mapMarkers.push({
      id: `incident-${feature.properties?.incident_id}`,
      lon: coordinates[0],
      lat: coordinates[1],
      color: feature.properties?.location_verification_status === 'verified' ? '#2dd4bf' : '#f59e0b',
      radius: 9,
      title: feature.properties?.title || 'Marine incident observation',
      subtitle: `Public location · ${feature.properties?.location_verification_status || 'unverified'}`,
      details: [
        { label: 'Incident', value: feature.properties?.incident_id || '—' },
        { label: 'Category', value: (feature.properties?.categories || []).join(', ') || '—' },
        { label: 'Created', value: feature.properties?.created_at || '—' },
      ],
      note: 'User-published location. An AI prediction is not a verified environmental violation.',
    });
  }

  const searchNearby = () => {
    const lat = Number(nearbyLatitude);
    const lon = Number(nearbyLongitude);
    const radius = Number(nearbyRadius);
    if (!nearbyLatitude.trim() || !nearbyLongitude.trim() || !Number.isFinite(lat) || !Number.isFinite(lon) || !Number.isFinite(radius)) return;
    nearbyState.execute(lat, lon, radius, nearbyCategory, nearbyStateFilter);
  };

  const runReverseGeocode = () => {
    const lat = Number(nearbyLatitude);
    const lon = Number(nearbyLongitude);
    if (!nearbyLatitude.trim() || !nearbyLongitude.trim() || !Number.isFinite(lat) || !Number.isFinite(lon)) return;
    reverseGeoState.execute(lat, lon);
  };

  return (
    <div className="space-y-5">
      <PageHeader
        category="Core Operations"
        title="Marine Intelligence Map"
        description="Interactive ocean geospatial workspace for saved historical snapshots and explicitly public incident GeoJSON points. Restricted locations are excluded; no simulated markers are added."
        statusBadge={<Badge variant="cyan">Snapshot + Incident Search Wired</Badge>}
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={() => layerState.execute()}
            disabled={layerState.isLoading}
          >
            Sync Layers
          </Button>
        }
      />

      <div className="rounded-md border border-cyan-500/30 bg-cyan-500/6 px-3.5 py-2.5 text-xs text-ice-200">
        Wired to <code className="font-mono text-cyan-300">GET /api/v1/vessels/snapshot</code>,{' '}
        <code className="font-mono text-cyan-300">GET /api/v1/illegal-fishing/assessments-snapshot</code>,{' '}
        <code className="font-mono text-cyan-300">GET /api/v1/location/incidents/geojson</code>,{' '}
        <code className="font-mono text-cyan-300">GET /api/v1/location/reverse-geocode</code>, and{' '}
        <code className="font-mono text-cyan-300">GET /api/v1/location/datasets</code>.
        Nearby results only include explicitly public incident points.
      </div>

      {layerState.isError ? (
        <ErrorState
          title="Spatial layer sync failed"
          message={layerState.error?.message}
          code={layerState.error?.code}
          onRetry={() => layerState.execute()}
          compact
        />
      ) : null}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="space-y-4 xl:col-span-9" padding>
          <div className="flex flex-wrap items-center justify-between gap-3">
            <div className="flex items-center gap-2 text-xs font-medium text-ice-200">
              <Map className="h-4 w-4 text-cyan-400" aria-hidden="true" />
              <span>Interactive Basin Canvas</span>
            </div>
            <div className="flex flex-wrap items-center gap-2">
              <select
                aria-label="Basin focus"
                value={basinId}
                onChange={(e) => setBasinId(e.target.value)}
                className="rounded-md border border-ocean-600 bg-ocean-900 px-2.5 py-1.5 text-xs text-ice-200 focus:border-cyan-400 focus:outline-none"
              >
                {MAP_BASIN_PRESETS.map((b) => (
                  <option key={b.id} value={b.id} className="bg-ocean-900">
                    {b.label}
                  </option>
                ))}
              </select>
              <select
                aria-label="Basemap style"
                value={settings.basemapId}
                onChange={(e) => updateSetting('basemapId', e.target.value)}
                className="rounded-md border border-ocean-600 bg-ocean-900 px-2.5 py-1.5 text-xs text-ice-200 focus:border-cyan-400 focus:outline-none"
              >
                {MAP_BASEMAPS.map((bm) => (
                  <option key={bm.id} value={bm.id} className="bg-ocean-900">
                    {bm.label}
                  </option>
                ))}
              </select>
            </div>
          </div>

          <MarineMapCanvas
            basinId={basinId}
            basemapId={settings.basemapId}
            showGraticule={settings.showGraticule}
            coordinateFormat={settings.coordinateFormat}
            heightClass="h-[520px]"
            enabledOverlayLabels={armedLayers.map((l) => l.label)}
            markers={mapMarkers}
          />
        </Card>

        <div className="space-y-4 xl:col-span-3">
          <Card className="space-y-4">
            <CardHeader
              title="Display Controls"
              subtitle="Client-side cartographic preferences"
              icon={Compass}
            />
            <div className="space-y-3.5">
              <Toggle
                checked={settings.showGraticule}
                onChange={(val) => updateSetting('showGraticule', val)}
                label="Coordinate Graticule"
                description="Show 15° latitude/longitude grid lines"
              />
              <Select
                id="coord-format"
                label="Coordinate Format"
                value={settings.coordinateFormat}
                onChange={(e) => updateSetting('coordinateFormat', e.target.value)}
                options={[
                  { value: 'decimal', label: 'Decimal Degrees (DD)' },
                  { value: 'dms', label: 'Degrees Minutes Seconds (DMS)' },
                ]}
              />
            </div>
          </Card>

          <Card className="space-y-4">
            <CardHeader
              title="Planned Data Layers"
              subtitle="GeoJSON overlays awaiting FastAPI"
              icon={Layers}
            />
            <div className="space-y-2.5">
              {PLANNED_LAYERS.map((layer) => (
                <label
                  key={layer.id}
                  className="flex cursor-pointer items-center justify-between gap-2 rounded-md border border-ocean-700 bg-ocean-900/70 px-2.5 py-2 transition-colors hover:border-ocean-600"
                >
                  <div className="flex min-w-0 items-center gap-2">
                    <span
                      className="h-2.5 w-2.5 shrink-0 rounded-sm"
                      style={{ backgroundColor: layer.color }}
                      aria-hidden="true"
                    />
                    <div className="min-w-0">
                      <div className="truncate text-xs font-medium text-ice-200">
                        {layer.label}
                      </div>
                      <div className="truncate font-mono text-[10px] text-ice-400">
                        {layer.service}
                      </div>
                    </div>
                  </div>
                  <input
                    type="checkbox"
                    checked={Boolean(enabledLayers[layer.id])}
                    onChange={() => toggleLayer(layer.id)}
                    className="h-3.5 w-3.5 accent-cyan-400"
                  />
                </label>
              ))}
            </div>

            {armedLayers.length === 0 ? (
              <EmptyState
                icon={Layers}
                title="No overlays armed"
                description="Select layers to prepare them for GeoJSON binding when backend routes are ready."
                compact
              />
            ) : mapMarkers.length > 0 ? (
              <div className="rounded-md border border-teal-500/35 bg-teal-500/8 px-3 py-2 text-[11px] leading-relaxed text-teal-200">
                Rendering {mapMarkers.length} real coordinate points from saved GFW/screening snapshots (historical data, not live AIS). Tip: focus Atlantic Basin and pan south to ~40°S, 60°W for Argentine sample events.
              </div>
            ) : (
              <div className="rounded-md border border-amber-500/30 bg-amber-500/6 px-3 py-2 text-[11px] leading-relaxed text-amber-200">
                {armedLayers.length} layer{armedLayers.length > 1 ? 's' : ''} armed. Click &ldquo;Sync Layers&rdquo; to load real saved historical coordinates from FastAPI.
              </div>
            )}
          </Card>

          <Card className="space-y-3">
            <CardHeader title="Nearby public incidents" subtitle="Search explicitly published GeoJSON points. Restricted locations are excluded." icon={Map} />
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[11px] text-ice-300">Latitude
                <input type="number" min="-90" max="90" step="any" value={nearbyLatitude} onChange={(e) => setNearbyLatitude(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-1.5 text-xs text-ice-100" />
              </label>
              <label className="text-[11px] text-ice-300">Longitude
                <input type="number" min="-180" max="180" step="any" value={nearbyLongitude} onChange={(e) => setNearbyLongitude(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-1.5 text-xs text-ice-100" />
              </label>
            </div>
            <div className="grid grid-cols-2 gap-2">
              <label className="text-[11px] text-ice-300">Radius (km)
                <input type="number" min="0.1" max="500" step="any" value={nearbyRadius} onChange={(e) => setNearbyRadius(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-1.5 text-xs text-ice-100" />
              </label>
              <label className="text-[11px] text-ice-300">Category
                <select value={nearbyCategory} onChange={(e) => setNearbyCategory(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-1.5 text-xs text-ice-100">
                  <option value="all">All categories</option>
                  <option value="marine_debris">Marine debris</option>
                  <option value="oil_spill">Oil spill</option>
                  <option value="hab">HAB</option>
                  <option value="coral_reef">Coral reef</option>
                  <option value="coral_bleaching">Coral bleaching</option>
                  <option value="marine_animals">Marine animals</option>
                  <option value="illegal_fishing">Illegal fishing</option>
                  <option value="weather">Weather</option>
                </select>
              </label>
            </div>
            <label className="block text-[11px] text-ice-300">State filter (optional)
              <input type="text" placeholder="e.g. Maharashtra" value={nearbyStateFilter} onChange={(e) => setNearbyStateFilter(e.target.value)} className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-2 py-1.5 text-xs text-ice-100" />
            </label>
            <div className="flex flex-wrap gap-2">
              <Button variant="secondary" size="sm" icon={Compass} onClick={searchNearby} disabled={!nearbyLatitude || !nearbyLongitude || nearbyState.isLoading}>
                {nearbyState.isLoading ? 'Searching…' : 'Find incidents'}
              </Button>
              <Button variant="secondary" size="sm" icon={Search} onClick={runReverseGeocode} disabled={!nearbyLatitude || !nearbyLongitude || reverseGeoState.isLoading}>
                {reverseGeoState.isLoading ? 'Looking up…' : 'Reverse geocode'}
              </Button>
            </div>
            {nearbyState.isError && <p role="alert" className="text-[11px] text-red-300">{nearbyState.error?.message || 'Nearby search failed.'}</p>}
            {nearbyState.data && (
              <p role="status" className="text-[11px] text-teal-200">
                {nearbyState.data.count ?? nearbyState.data.features?.length ?? 0} public incident point(s) found.
              </p>
            )}
            {reverseGeoState.isError && <p role="alert" className="text-[11px] text-red-300">{reverseGeoState.error?.message || 'Reverse geocoding failed.'}</p>}
            {reverseGeoState.data && (
              <div className="rounded border border-ocean-700 bg-ocean-950/80 p-2.5 text-[11px] text-ice-200">
                <div className="font-mono text-[10px] text-cyan-300">
                  {reverseGeoState.data.status} ({reverseGeoState.data.provider})
                </div>
                <p className="mt-1">{reverseGeoState.data.display_name || reverseGeoState.data.message || reverseGeoState.data.note || 'No address resolved.'}</p>
              </div>
            )}
          </Card>

          <Card className="space-y-3">
            <CardHeader title="Boundary Dataset Provenance" subtitle="Verified source registry (no fabricated EEZ/CRZ polygons)" icon={Database} />
            <Button variant="secondary" size="sm" icon={Database} onClick={() => datasetsState.execute()} disabled={datasetsState.isLoading}>
              {datasetsState.isLoading ? 'Loading…' : 'Load dataset registry'}
            </Button>
            {datasetsState.isError && <p role="alert" className="text-[11px] text-red-300">{datasetsState.error?.message}</p>}
            {datasetsState.data?.datasets && (
              <ul className="space-y-2 text-[11px]">
                {datasetsState.data.datasets.map((ds) => (
                  <li key={ds.id} className="rounded border border-ocean-700 bg-ocean-950/70 p-2 text-ice-300">
                    <div className="font-medium text-ice-100">{ds.name}</div>
                    <div className="font-mono text-[10px] text-cyan-300">{ds.status}</div>
                    {ds.limitations && <div className="mt-0.5 text-[10px] text-ice-400">{ds.limitations}</div>}
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>
      </div>
    </div>
  );
}

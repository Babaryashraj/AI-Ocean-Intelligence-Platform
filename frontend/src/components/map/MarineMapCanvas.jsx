import { useEffect, useMemo, useState } from 'react';
import L from 'leaflet';
import {
  CircleMarker,
  MapContainer,
  Marker,
  Polyline,
  Popup,
  ScaleControl,
  TileLayer,
  useMap,
  useMapEvents,
} from 'react-leaflet';
import { Compass, Layers, WifiOff } from 'lucide-react';
import { MAP_BASEMAPS, MAP_BASIN_PRESETS } from '../../config/modules.js';

function formatCoord(value, axis, format = 'decimal') {
  if (typeof value !== 'number' || Number.isNaN(value)) return '—';
  const hemi = axis === 'lat' ? (value >= 0 ? 'N' : 'S') : value >= 0 ? 'E' : 'W';
  const abs = Math.abs(value);

  if (format === 'dms') {
    const deg = Math.floor(abs);
    const minFloat = (abs - deg) * 60;
    const min = Math.floor(minFloat);
    const sec = Math.round((minFloat - min) * 60);
    return `${deg}°${String(min).padStart(2, '0')}′${String(sec).padStart(2, '0')}″ ${hemi}`;
  }

  return `${abs.toFixed(3)}° ${hemi}`;
}

function buildGraticuleLines(step = 15) {
  const lines = [];
  const labels = [];

  for (let lat = -60; lat <= 75; lat += step) {
    lines.push({
      id: `lat-${lat}`,
      positions: [
        [lat, -180],
        [lat, 180],
      ],
    });
    if (lat !== 0) {
      labels.push({
        id: `lbl-lat-${lat}`,
        pos: [lat, 0],
        text: `${Math.abs(lat)}°${lat > 0 ? 'N' : 'S'}`,
      });
    }
  }

  for (let lon = -180; lon <= 180; lon += step) {
    lines.push({
      id: `lon-${lon}`,
      positions: [
        [-75, lon],
        [80, lon],
      ],
    });
    if (lon !== 0 && Math.abs(lon) < 180) {
      labels.push({
        id: `lbl-lon-${lon}`,
        pos: [0, lon],
        text: `${Math.abs(lon)}°${lon > 0 ? 'E' : 'W'}`,
      });
    }
  }

  return { lines, labels };
}

function ViewSynchronizer({ center, zoom }) {
  const map = useMap();

  useEffect(() => {
    map.setView(center, zoom, { animate: false });
  }, [center, zoom, map]);

  return null;
}

function MapCursorTracker({ onMove, onZoom }) {
  useMapEvents({
    mousemove(e) {
      onMove({ lat: e.latlng.lat, lng: e.latlng.lng });
    },
    mouseout() {
      onMove(null);
    },
    zoomend(e) {
      onZoom(e.target.getZoom());
    },
  });

  return null;
}

export function MarineMapCanvas({
  basinId = 'indian-ocean',
  basemapId = 'carto-dark',
  showGraticule = true,
  coordinateFormat = 'decimal',
  heightClass = 'h-[360px]',
  enabledOverlayLabels = [],
  markers = [],
}) {
  const preset =
    MAP_BASIN_PRESETS.find((b) => b.id === basinId) || MAP_BASIN_PRESETS[0];
  const basemap =
    MAP_BASEMAPS.find((b) => b.id === basemapId) || MAP_BASEMAPS[0];

  const [cursorCoords, setCursorCoords] = useState(null);
  const [currentZoom, setCurrentZoom] = useState(preset.zoom);
  const [tileErrors, setTileErrors] = useState(0);

  useEffect(() => {
    setTileErrors(0);
    setCurrentZoom(preset.zoom);
  }, [basemapId, preset.zoom]);

  const graticule = useMemo(() => buildGraticuleLines(15), []);

  const labelIcons = useMemo(() => {
    const map = {};
    graticule.labels.forEach((lbl) => {
      map[lbl.id] = L.divIcon({
        className: 'ocean-graticule-label',
        html: `<span>${lbl.text}</span>`,
        iconSize: [36, 14],
        iconAnchor: [0, 7],
      });
    });
    return map;
  }, [graticule]);

  return (
    <div className={`relative w-full overflow-hidden rounded-md border border-ocean-700 bg-ocean-950 ${heightClass}`}>
      <MapContainer
        center={preset.center}
        zoom={preset.zoom}
        minZoom={2}
        maxZoom={12}
        worldCopyJump
        className="h-full w-full"
        zoomControl
      >
        <ViewSynchronizer center={preset.center} zoom={preset.zoom} />
        <MapCursorTracker onMove={setCursorCoords} onZoom={setCurrentZoom} />

        <TileLayer
          key={basemap.id}
          url={basemap.url}
          attribution={basemap.attribution}
          subdomains={basemap.subdomains}
          eventHandlers={{
            tileerror: () => {
              setTileErrors((count) => Math.min(count + 1, 99));
            },
            tileload: () => {
              setTileErrors(0);
            },
          }}
        />

        {showGraticule
          ? graticule.lines.map((line) => (
              <Polyline
                key={line.id}
                positions={line.positions}
                pathOptions={{
                  color: '#22d3ee',
                  weight: 0.6,
                  opacity: 0.2,
                  dashArray: '3 5',
                  interactive: false,
                }}
              />
            ))
          : null}

        {showGraticule && currentZoom <= 5
          ? graticule.labels.map((lbl) => (
              <Marker
                key={lbl.id}
                position={lbl.pos}
                icon={labelIcons[lbl.id]}
                interactive={false}
              />
            ))
          : null}

        {markers.map((marker) => (
          <CircleMarker
            key={marker.id}
            center={[marker.lat, marker.lon]}
            radius={marker.radius || 7}
            pathOptions={{
              color: marker.color || '#22d3ee',
              fillColor: marker.color || '#22d3ee',
              fillOpacity: 0.72,
              weight: 2,
            }}
          >
            <Popup>
              <div className="min-w-[180px] space-y-1 text-xs text-slate-900">
                <div className="font-semibold">{marker.title}</div>
                {marker.subtitle ? <div className="text-[11px] text-slate-700">{marker.subtitle}</div> : null}
                {marker.details ? (
                  <div className="space-y-0.5 border-t border-slate-200 pt-1 text-[11px]">
                    {marker.details.map((row) => (
                      <div key={row.label} className="flex justify-between gap-3">
                        <span className="text-slate-500">{row.label}:</span>
                        <span className="font-mono">{row.value}</span>
                      </div>
                    ))}
                  </div>
                ) : null}
                {marker.note ? (
                  <div className="border-t border-slate-200 pt-1 text-[10px] italic text-amber-700">
                    {marker.note}
                  </div>
                ) : null}
              </div>
            </Popup>
          </CircleMarker>
        ))}

        <ScaleControl position="bottomright" imperial={false} />
      </MapContainer>

      {/* Top-left coordinate & layer indicator */}
      <div className="pointer-events-none absolute top-2.5 left-12 z-[400] flex flex-wrap items-center gap-1.5">
        <div className="inline-flex items-center gap-1.5 rounded border border-ocean-700 bg-ocean-900/90 px-2.5 py-1 font-mono text-[11px] text-ice-200">
          <Compass className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
          <span>{preset.label}</span>
          <span className="text-ocean-600">·</span>
          <span className="text-ice-400">Z{currentZoom}</span>
        </div>

        {enabledOverlayLabels.length > 0 && markers.length === 0 ? (
          <div className="inline-flex items-center gap-1.5 rounded border border-amber-500/35 bg-ocean-900/92 px-2.5 py-1 text-[11px] text-amber-200">
            <Layers className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {enabledOverlayLabels.length} layer{enabledOverlayLabels.length > 1 ? 's' : ''} armed (sync to load)
            </span>
          </div>
        ) : null}
        {markers.length > 0 ? (
          <div className="inline-flex items-center gap-1.5 rounded border border-teal-500/40 bg-ocean-900/92 px-2.5 py-1 text-[11px] text-teal-300">
            <Layers className="h-3.5 w-3.5 shrink-0" aria-hidden="true" />
            <span>
              {markers.length} verified snapshot point{markers.length === 1 ? '' : 's'} plotted
            </span>
          </div>
        ) : null}
      </div>

      {/* Bottom-left live cursor coordinates */}
      <div className="pointer-events-none absolute bottom-2.5 left-2.5 z-[400] rounded border border-ocean-700 bg-ocean-900/90 px-2.5 py-1 font-mono text-[11px] text-ice-300 tabular-nums">
        {cursorCoords ? (
          <>
            <span>{formatCoord(cursorCoords.lat, 'lat', coordinateFormat)}</span>
            <span className="mx-1.5 text-ocean-600">|</span>
            <span>{formatCoord(cursorCoords.lng, 'lng', coordinateFormat)}</span>
          </>
        ) : (
          <span>Move cursor over map for coordinates</span>
        )}
      </div>

      {/* Graceful notice when map tiles cannot be reached (offline/restricted network) */}
      {tileErrors >= 3 ? (
        <div className="pointer-events-none absolute right-2.5 bottom-9 z-[400] flex items-center gap-1.5 rounded border border-ocean-600 bg-ocean-900/92 px-2.5 py-1 text-[11px] text-ice-300">
          <WifiOff className="h-3.5 w-3.5 text-amber-300" aria-hidden="true" />
          <span>Basemap tiles unreachable; showing coordinate grid only.</span>
        </div>
      ) : null}
    </div>
  );
}

import { CircleMarker, MapContainer, Popup, ScaleControl, TileLayer, useMapEvents } from 'react-leaflet';
import { MAP_BASEMAPS } from '../../config/modules.js';

function ClickSelector({ onSelect }) {
  useMapEvents({
    click(e) {
      if (onSelect) {
        onSelect({
          latitude: Number(e.latlng.lat.toFixed(6)),
          longitude: Number(e.latlng.lng.toFixed(6)),
        });
      }
    },
  });
  return null;
}

export function PortalLocationPicker({
  selected = null,
  onSelect = null,
  incidents = [],
  heightClass = 'h-[280px]',
}) {
  const basemap = MAP_BASEMAPS[0];
  const center =
    selected && Number.isFinite(selected.latitude) && Number.isFinite(selected.longitude)
      ? [selected.latitude, selected.longitude]
      : [15.0, 74.0];

  return (
    <div className={`relative w-full overflow-hidden rounded-lg border border-ocean-700 bg-ocean-950 ${heightClass}`}>
      <MapContainer center={center} zoom={5} minZoom={2} maxZoom={14} className="h-full w-full" scrollWheelZoom>
        <TileLayer url={basemap.url} attribution={basemap.attribution} subdomains={basemap.subdomains} />
        {onSelect ? <ClickSelector onSelect={onSelect} /> : null}

        {incidents.map((item) => {
          const coords = item.location_geojson?.coordinates;
          if (!Array.isArray(coords) || coords.length !== 2) return null;
          return (
            <CircleMarker
              key={item.id}
              center={[coords[1], coords[0]]}
              radius={6}
              pathOptions={{ color: '#2dd4bf', fillColor: '#2dd4bf', fillOpacity: 0.7, weight: 1.5 }}
            >
              <Popup>
                <div className="text-xs text-slate-900">
                  <div className="font-semibold">{item.title}</div>
                  <div>{item.category_label || item.category}</div>
                  <div className="font-mono text-[10px]">Status: {item.state}</div>
                </div>
              </Popup>
            </CircleMarker>
          );
        })}

        {selected && Number.isFinite(selected.latitude) && Number.isFinite(selected.longitude) ? (
          <CircleMarker
            center={[selected.latitude, selected.longitude]}
            radius={8}
            pathOptions={{ color: '#f59e0b', fillColor: '#f59e0b', fillOpacity: 0.85, weight: 2 }}
          >
            <Popup>
              <div className="font-mono text-xs text-slate-900">
                {selected.latitude.toFixed(5)}, {selected.longitude.toFixed(5)} (EPSG:4326)
              </div>
            </Popup>
          </CircleMarker>
        ) : null}
        <ScaleControl position="bottomright" imperial={false} />
      </MapContainer>
      {onSelect ? (
        <div className="pointer-events-none absolute top-2 left-12 z-[400] rounded border border-ocean-700 bg-ocean-900/90 px-2.5 py-1 text-[11px] text-ice-200">
          Click on the map to set EPSG:4326 coordinates
        </div>
      ) : null}
    </div>
  );
}

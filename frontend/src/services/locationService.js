import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

async function locationFetch(path, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const response = await fetch(`${base}/api/v1/location${path}`, {
    ...options,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...options.headers,
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(formatFastApiErrorDetail(body, `Request failed (${response.status})`));
    err.status = response.status;
    err.data = body;
    throw err;
  }
  return body;
}

export const locationService = {
  getHealth: () => locationFetch('/health'),

  reverseGeocode: (latitude, longitude) => {
    const qs = new URLSearchParams({ latitude: String(latitude), longitude: String(longitude) }).toString();
    return locationFetch(`/reverse-geocode?${qs}`);
  },

  validateGeojson: (geometry) =>
    locationFetch('/validate-geojson', {
      method: 'POST',
      body: JSON.stringify({ geometry }),
    }),

  listDatasets: () => locationFetch('/datasets'),

  nearbyAuthorities: ({ latitude, longitude, state, district, category } = {}) => {
    const params = { latitude: String(latitude), longitude: String(longitude) };
    if (state) params.state = state;
    if (district) params.district = district;
    if (category) params.category = category;
    return locationFetch(`/authorities/nearby?${new URLSearchParams(params).toString()}`);
  },

  routePreview: (payload) =>
    locationFetch('/route-preview', {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  searchPublicIncidentsGeojson: ({ latitude, longitude, radiusKm, category, state } = {}) => {
    const params = new URLSearchParams();
    if (latitude !== '' && latitude !== null && latitude !== undefined) params.set('latitude', String(latitude));
    if (longitude !== '' && longitude !== null && longitude !== undefined) params.set('longitude', String(longitude));
    if (radiusKm !== '' && radiusKm !== null && radiusKm !== undefined) params.set('radius_km', String(radiusKm));
    if (category && category !== 'all') params.set('category', category);
    if (state && state.trim()) params.set('state', state.trim());
    const qs = params.toString();
    return locationFetch(`/incidents/geojson${qs ? `?${qs}` : ''}`);
  },

  importBoundaryDataset: (payload, token) =>
    locationFetch('/datasets/import', {
      method: 'POST',
      headers: token ? { Authorization: `Bearer ${token}` } : {},
      body: JSON.stringify(payload),
    }),

  getDatasetGeojson: (datasetId) =>
    locationFetch(`/datasets/${encodeURIComponent(datasetId)}/geojson`),
};

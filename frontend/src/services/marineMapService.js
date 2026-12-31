import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Marine Intelligence Map Spatial Layer Service
 * Fetches real saved historical coordinates from:
 * - GET /api/v1/vessels/snapshot
 * - GET /api/v1/illegal-fishing/assessments-snapshot
 * Never fabricates positions or polygons.
 */
export const marineMapService = {
  moduleName: 'Marine Intelligence Map',
  endpoints: {
    list: '/api/v1/vessels/snapshot',
    summary: '/api/v1/illegal-fishing/assessments-snapshot',
    detail: null,
    analyze: null,
  },
  isConfigured: true,

  async getVesselSnapshot(config = {}) {
    ensureEndpointConfigured(this.moduleName, '/api/v1/vessels/snapshot', 'vessel snapshot');
    const response = await apiClient.get('/api/v1/vessels/snapshot', {
      params: { page: 1, page_size: 200 },
      ...config,
    });
    return response.data;
  },

  async getIllegalFishingSnapshot(config = {}) {
    ensureEndpointConfigured(
      this.moduleName,
      '/api/v1/illegal-fishing/assessments-snapshot',
      'illegal fishing snapshot'
    );
    const response = await apiClient.get('/api/v1/illegal-fishing/assessments-snapshot', config);
    return response.data;
  },

  async listRecords(params = {}, config = {}) {
    const [vessels, assessments] = await Promise.all([
      this.getVesselSnapshot(config).catch(() => null),
      this.getIllegalFishingSnapshot(config).catch(() => null),
    ]);
    return {
      vessels: vessels?.records || [],
      vesselsMeta: vessels
        ? {
            source: vessels.source,
            data_mode: vessels.data_mode,
            date_range: vessels.date_range,
            retrieved_at: vessels.retrieved_at,
          }
        : null,
      assessments: assessments?.records || [],
      assessmentsMeta: assessments
        ? {
            source: assessments.source,
            data_mode: assessments.data_mode,
            polygon_geometries_present: assessments.polygon_geometries_present,
            notice: assessments.notice,
          }
        : null,
    };
  },

  async findNearbyIncidents(latitude, longitude, radiusKm = 25) {
    ensureEndpointConfigured(this.moduleName, '/api/v1/incidents/nearby', 'nearby incidents');
    const response = await apiClient.get('/api/v1/incidents/nearby', {
      params: { latitude, longitude, radius_km: radiusKm, limit: 200 },
    });
    return response.data;
  },
};

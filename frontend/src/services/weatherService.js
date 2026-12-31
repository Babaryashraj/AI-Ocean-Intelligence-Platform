import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Module 6: Cyclone and Weather Monitoring Service
 * Verified FastAPI routes in ai_service/routers/weather_router.py
 */
export const WEATHER_ENDPOINTS = {
  health: '/api/v1/weather/health',
  forecast: '/api/v1/weather/forecast',
  assessRisk: '/api/v1/weather/assess-risk',
};

export const weatherService = {
  moduleName: 'Cyclone and Weather Monitoring',
  endpoints: {
    summary: WEATHER_ENDPOINTS.health,
    list: WEATHER_ENDPOINTS.forecast,
    detail: null,
    analyze: WEATHER_ENDPOINTS.assessRisk,
  },
  isConfigured: true,

  async getHealth(config = {}) {
    ensureEndpointConfigured(this.moduleName, WEATHER_ENDPOINTS.health, 'health');
    const response = await apiClient.get(WEATHER_ENDPOINTS.health, config);
    return response.data;
  },

  async getForecast(params = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, WEATHER_ENDPOINTS.forecast, 'forecast');
    const response = await apiClient.get(WEATHER_ENDPOINTS.forecast, { params, ...config });
    return response.data;
  },

  async assessRiskPayload(payload, options = {}, config = {}) {
    ensureEndpointConfigured(this.moduleName, WEATHER_ENDPOINTS.assessRisk, 'risk assessment');
    const response = await apiClient.post(
      WEATHER_ENDPOINTS.assessRisk,
      {
        payload,
        station_name: options.stationName || undefined,
        station_code: options.stationCode || undefined,
      },
      config
    );
    return response.data;
  },

  async getSummary(params = {}, config = {}) {
    return this.getHealth(config);
  },

  async listRecords(params = {}, config = {}) {
    return this.getForecast(params, config);
  },

  async submitAnalysis(payload, config = {}) {
    return this.assessRiskPayload(payload, {}, config);
  },
};

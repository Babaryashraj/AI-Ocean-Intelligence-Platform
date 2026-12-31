import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Module 9: Coral Health / Disease Classification Service
 * Honest status-only endpoint — no standalone multi-class coral disease checkpoint
 * is bundled or verified on Hugging Face Hub without duplicating Module 5 binary bleaching.
 */
export const CORAL_HEALTH_ENDPOINTS = {
  health: '/api/v1/coral-health/health',
};

export const coralHealthService = {
  moduleName: 'Coral Health / Condition Classification',
  endpoints: {
    summary: CORAL_HEALTH_ENDPOINTS.health,
    list: null,
    detail: null,
    analyze: null,
  },
  isConfigured: false,

  async getHealth(config = {}) {
    ensureEndpointConfigured(this.moduleName, CORAL_HEALTH_ENDPOINTS.health, 'health');
    const response = await apiClient.get(CORAL_HEALTH_ENDPOINTS.health, config);
    return response.data;
  },
};

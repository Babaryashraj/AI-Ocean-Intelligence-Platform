import { apiClient, ensureEndpointConfigured } from './apiClient.js';

/**
 * Module 5: Coral Bleaching Monitoring Service
 * FastAPI health endpoint reports checkpoint status honestly until
 * `bleaching_bioclip_lora_best.pt` is placed in `models/coral_bleaching/`.
 */
export const CORAL_BLEACHING_ENDPOINTS = {
  health: '/api/v1/coral-bleaching/health',
  detect: '/api/v1/coral-bleaching/detect',
};

export const coralBleachingService = {
  moduleName: 'Coral Bleaching Monitoring',
  fileFieldName: 'file',
  endpoints: {
    summary: CORAL_BLEACHING_ENDPOINTS.health,
    list: null,
    detail: null,
    analyze: CORAL_BLEACHING_ENDPOINTS.detect,
  },
  isConfigured: true,
  uploadTimeoutMs: 90000,

  async getSummary(config = {}) {
    ensureEndpointConfigured(this.moduleName, CORAL_BLEACHING_ENDPOINTS.health, 'health');
    const response = await apiClient.get(CORAL_BLEACHING_ENDPOINTS.health, config);
    return response.data;
  },

  async listRecords() {
    ensureEndpointConfigured(this.moduleName, null, 'list');
  },

  async uploadAnalysis({ file, onUploadProgress, config = {} } = {}) {
    ensureEndpointConfigured(this.moduleName, CORAL_BLEACHING_ENDPOINTS.detect, 'detect');
    const formData = new FormData();
    if (file) formData.append('file', file);
    const response = await apiClient.post(CORAL_BLEACHING_ENDPOINTS.detect, formData, {
      timeout: this.uploadTimeoutMs,
      ...config,
      onUploadProgress,
    });
    return response.data;
  },
};

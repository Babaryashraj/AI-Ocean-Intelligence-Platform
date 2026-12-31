import { createModuleService } from './moduleServiceFactory.js';

/**
 * Coral Reef Monitoring Service
 * Verified endpoint: POST /api/coral-reef/segment
 * Optional query params: include_mask=true
 */
export const coralReefService = createModuleService({
  moduleName: 'Coral Reef Monitoring',
  fileFieldName: 'file',
  uploadTimeoutMs: 90000,
  endpoints: {
    summary: null,
    list: null,
    detail: null,
    analyze: '/api/coral-reef/segment?include_mask=true',
  },
});

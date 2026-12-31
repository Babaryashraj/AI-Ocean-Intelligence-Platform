import { createModuleService } from './moduleServiceFactory.js';

/**
 * Marine Debris Detection Service
 * Verified endpoint: POST /api/marine-debris/detect
 * Optional query params: include_annotated=true, conf=0.25
 */
export const debrisService = createModuleService({
  moduleName: 'Marine Debris Detection',
  fileFieldName: 'file',
  endpoints: {
    summary: null,
    list: null,
    detail: null,
    analyze: '/api/marine-debris/detect?include_annotated=true',
  },
});

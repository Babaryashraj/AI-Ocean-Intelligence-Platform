import { createModuleService } from './moduleServiceFactory.js';

/**
 * Oil Spill Detection Service
 * Verified endpoint: POST /api/oil-spill/detect
 * Optional query params: include_mask=true, save_geotiff=false
 */
export const oilSpillService = createModuleService({
  moduleName: 'Oil Spill Detection',
  fileFieldName: 'file',
  endpoints: {
    summary: null,
    list: null,
    detail: null,
    analyze: '/api/oil-spill/detect?include_mask=true',
  },
});

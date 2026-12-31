import { createModuleService } from './moduleServiceFactory.js';

/**
 * Harmful Algal Bloom (HAB) Detection Service
 * Verified endpoint: POST /api/hab/detect
 * Request: multipart/form-data with required field `file`
 *   - GeoTIFF format (.tif or .tiff)
 *   - Exactly 10 Sentinel-2 bands
 *   - Dimensions: 256 × 256
 * Verified response keys:
 *   model, prediction, hab_probability, non_hab_probability, input_bands, image_size, warning
 * Unverified endpoints remain null (pending configuration).
 */
export const habService = createModuleService({
  moduleName: 'Harmful Algal Bloom Detection',
  fileFieldName: 'file',
  endpoints: {
    summary: null, // PENDING CONFIGURATION
    list: null,    // PENDING CONFIGURATION
    detail: null,  // PENDING CONFIGURATION
    analyze: '/api/hab/detect',
  },
});

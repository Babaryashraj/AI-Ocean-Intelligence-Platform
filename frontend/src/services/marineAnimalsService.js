import { createModuleService } from './moduleServiceFactory.js';

/**
 * Module 10: Marine Animal Detection Service
 * Wired to FathomNet 2025 MBARI Benthic Supercategory Detector (YOLO11x, 29 classes).
 */
export const MARINE_ANIMALS_ENDPOINTS = {
  health: '/api/v1/marine-animals/health',
  detect: '/api/v1/marine-animals/detect?include_annotated=true',
};

export const marineAnimalsService = createModuleService({
  moduleName: 'Marine Animal Detection',
  fileFieldName: 'file',
  uploadTimeoutMs: 45000,
  endpoints: {
    summary: MARINE_ANIMALS_ENDPOINTS.health,
    list: null,
    detail: null,
    analyze: MARINE_ANIMALS_ENDPOINTS.detect,
  },
});

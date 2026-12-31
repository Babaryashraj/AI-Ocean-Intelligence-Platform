import { apiClient, API_ERROR_CODES, ApiConfigError } from './apiClient.js';
import { env } from '../config/env.js';

/**
 * Verified FastAPI health endpoint path.
 */
export const HEALTH_ENDPOINT = '/api/health';

/**
 * Health check service wired to the confirmed `GET /api/health` FastAPI route.
 * Does NOT assume or fabricate any specific response schema.
 */
export const healthService = {
  endpoint: HEALTH_ENDPOINT,
  isConfigured: true,

  async check(config = {}) {
    if (!env.isApiBaseConfigured) {
      throw new ApiConfigError(
        'VITE_API_BASE_URL is not configured. Set it in your local .env file and restart the dev server to call GET /api/health.',
        API_ERROR_CODES.BASE_URL_NOT_CONFIGURED
      );
    }

    const startedAt = performance.now();
    const response = await apiClient.get(HEALTH_ENDPOINT, config);
    const latencyMs = Math.round(performance.now() - startedAt);

    return {
      status: response.status,
      statusText: response.statusText || 'OK',
      latencyMs,
      contentType: response.headers?.['content-type'] || 'unknown',
      url: `${env.apiBaseUrl}${HEALTH_ENDPOINT}`,
      data: response.data ?? null,
    };
  },
};

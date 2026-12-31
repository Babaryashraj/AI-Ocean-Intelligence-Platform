/**
 * Central runtime environment configuration.
 * API base URL is supplied through VITE_API_BASE_URL in frontend/.env.
 * Guards against trailing slashes and accidental duplicate `/api` suffixes
 * so every service builds clean paths such as `/api/health` and `/api/v1/...`.
 */

// Keep the standard local backend reachable when a developer starts Vite
// without a local .env file. Production builds still require explicit config.
const rawBaseUrl = import.meta.env.VITE_API_BASE_URL || (import.meta.env.DEV ? 'http://127.0.0.1:8000' : '');
const rawTimeout = Number(import.meta.env.VITE_API_TIMEOUT_MS);

function normalizeBaseUrl(value) {
  if (typeof value !== 'string') return '';
  let cleaned = value.trim().replace(/\/+$/, '');
  if (!cleaned) return '';
  // Prevent accidental duplicate `/api/api/...` when services already include `/api/...`.
  cleaned = cleaned.replace(/\/api(?:\/v1)?$/i, '');
  return cleaned;
}

const normalizedBaseUrl = normalizeBaseUrl(rawBaseUrl);

export const env = {
  apiBaseUrl: normalizedBaseUrl,
  rawApiBaseUrl: typeof rawBaseUrl === 'string' ? rawBaseUrl.trim() : '',
  appEnv: import.meta.env.VITE_APP_ENV || import.meta.env.MODE || 'development',
  apiTimeoutMs: Number.isFinite(rawTimeout) && rawTimeout > 0 ? rawTimeout : 60000,
  isApiBaseConfigured: normalizedBaseUrl.length > 0,
};

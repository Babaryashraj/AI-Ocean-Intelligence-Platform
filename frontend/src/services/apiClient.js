import axios from 'axios';
import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

/**
 * Error code constants for structured UI handling.
 */
export const API_ERROR_CODES = {
  ENDPOINT_PENDING_CONFIG: 'ENDPOINT_PENDING_CONFIG',
  BASE_URL_NOT_CONFIGURED: 'BASE_URL_NOT_CONFIGURED',
  INVALID_PATH_PARAM: 'INVALID_PATH_PARAM',
  TIMEOUT_ERROR: 'TIMEOUT_ERROR',
  REQUEST_CANCELED: 'REQUEST_CANCELED',
  NETWORK_ERROR: 'NETWORK_ERROR',
  HTTP_ERROR: 'HTTP_ERROR',
};

/**
 * Custom error used when a module service is invoked before its FastAPI
 * endpoint path or VITE_API_BASE_URL has been verified and configured.
 */
export class ApiConfigError extends Error {
  constructor(message, code = API_ERROR_CODES.ENDPOINT_PENDING_CONFIG, details = null) {
    super(message);
    this.name = 'ApiConfigError';
    this.code = code;
    this.details = details;
    this.isConfigError = true;
  }
}

/**
 * Prevent accidental duplicate `/api/api/` prefixes on relative request URLs.
 */
function normalizeRequestUrl(url) {
  if (typeof url !== 'string') return url;
  if (/^https?:\/\//i.test(url)) return url;
  const withSlash = url.startsWith('/') ? url : `/${url}`;
  return withSlash.replace(/^\/api\/api(\/|$)/i, '/api$1');
}

/**
 * Decode JSON error payloads even when axios requested `responseType: 'blob'`
 * (for example, PDF generation errors).
 */
async function extractResponseErrorData(data) {
  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    const type = (data.type || '').toLowerCase();
    if (type.includes('json') || type.includes('text') || data.size < 8192) {
      try {
        const text = await data.text();
        try {
          return JSON.parse(text);
        } catch {
          return text || null;
        }
      } catch {
        return null;
      }
    }
    return null;
  }
  return data ?? null;
}

function buildActionableHttpMessage(status, detail) {
  const cleanDetail = detail && detail.trim() ? detail.trim() : '';
  switch (status) {
    case 400:
      return cleanDetail || 'Bad request (HTTP 400). Check the submitted fields and try again.';
    case 401:
      return cleanDetail || 'Authentication required (HTTP 401). Enter a valid backend action token.';
    case 403:
      return cleanDetail || 'Access denied (HTTP 403). Verify authorization or upstream service permissions.';
    case 404:
      return cleanDetail || 'Requested resource or endpoint was not found (HTTP 404).';
    case 413:
      return cleanDetail || 'Uploaded file exceeds the backend maximum size limit (HTTP 413).';
    case 422:
      return cleanDetail || 'Validation failed (HTTP 422). Review the input fields and evidence JSON schema.';
    case 429:
      return cleanDetail || 'Rate limit or quota reached (HTTP 429). Wait briefly before retrying.';
    case 500:
      return cleanDetail || 'Internal backend error (HTTP 500). Check FastAPI logs for details.';
    case 503:
      return cleanDetail || 'Service temporarily unavailable (HTTP 503). Check backend readiness or external providers.';
    case 504:
      return cleanDetail || 'Gateway/upstream request timed out (HTTP 504). Retry after checking server status.';
    default:
      return cleanDetail || `Request failed with HTTP ${status}.`;
  }
}

/**
 * Single centralized Axios client for all FastAPI calls.
 */
export const apiClient = axios.create({
  baseURL: env.apiBaseUrl || undefined,
  timeout: env.apiTimeoutMs,
  headers: {
    Accept: 'application/json',
  },
});

apiClient.interceptors.request.use((config) => {
  if (config.url) {
    config.url = normalizeRequestUrl(config.url);
  }

  if (!config.baseURL && !/^https?:\/\//i.test(config.url || '')) {
    return Promise.reject(
      new ApiConfigError(
        'VITE_API_BASE_URL is not configured. Set it in frontend/.env and restart Vite to connect to FastAPI.',
        API_ERROR_CODES.BASE_URL_NOT_CONFIGURED
      )
    );
  }

  // Ensure multipart/form-data requests let the browser generate the exact boundary.
  if (typeof FormData !== 'undefined' && config.data instanceof FormData && config.headers) {
    if (typeof config.headers.delete === 'function') {
      config.headers.delete('Content-Type');
      config.headers.delete('content-type');
    } else {
      delete config.headers['Content-Type'];
      delete config.headers['content-type'];
    }
  }

  return config;
});

apiClient.interceptors.response.use(
  (response) => response,
  async (error) => {
    if (error?.isConfigError) {
      return Promise.reject(error);
    }

    if (axios.isCancel(error) || error?.code === 'ERR_CANCELED') {
      return Promise.reject({
        code: API_ERROR_CODES.REQUEST_CANCELED,
        message: 'Request was canceled.',
        status: null,
        isCanceled: true,
        raw: error,
      });
    }

    if (axios.isAxiosError(error)) {
      if (error.code === 'ECONNABORTED' || error.code === 'ETIMEDOUT') {
        const timeoutMs = error.config?.timeout || env.apiTimeoutMs;
        return Promise.reject({
          code: API_ERROR_CODES.TIMEOUT_ERROR,
          message: `Request timed out after ${Math.round(timeoutMs / 1000)}s. Check backend logs or wait before retrying.`,
          status: null,
          raw: error,
        });
      }

      if (!error.response) {
        const target = env.apiBaseUrl || '(VITE_API_BASE_URL unset)';
        return Promise.reject({
          code: API_ERROR_CODES.NETWORK_ERROR,
          message: `Unable to reach the FastAPI backend at ${target}. Verify FastAPI is running on port 8000 and CORS allows ${typeof window !== 'undefined' ? window.location.origin : 'this origin'}.`,
          status: null,
          raw: error,
        });
      }

      const parsedData = await extractResponseErrorData(error.response.data);
      const rawDetail = formatFastApiErrorDetail(parsedData, '');
      const message = buildActionableHttpMessage(error.response.status, rawDetail);

      return Promise.reject({
        code: API_ERROR_CODES.HTTP_ERROR,
        message,
        status: error.response.status,
        responseData: parsedData,
        raw: error,
      });
    }

    return Promise.reject({
      code: API_ERROR_CODES.HTTP_ERROR,
      message: error?.message || 'Unexpected client error.',
      status: null,
      raw: error,
    });
  }
);

/**
 * Guard helper for unverified FastAPI module endpoints.
 */
export function ensureEndpointConfigured(moduleName, endpointPath, actionLabel = 'request') {
  if (!env.isApiBaseConfigured) {
    throw new ApiConfigError(
      `Cannot execute ${moduleName} ${actionLabel}: VITE_API_BASE_URL is not set.`,
      API_ERROR_CODES.BASE_URL_NOT_CONFIGURED,
      { moduleName, actionLabel }
    );
  }

  if (!endpointPath) {
    throw new ApiConfigError(
      `${moduleName} ${actionLabel} endpoint is pending configuration. Wire the verified FastAPI route before calling this service.`,
      API_ERROR_CODES.ENDPOINT_PENDING_CONFIG,
      { moduleName, actionLabel }
    );
  }
}

/**
 * Connectivity probe against a supplied endpoint path.
 */
export async function probeConfiguredEndpoint(customPath) {
  const normalizedPath = typeof customPath === 'string' ? customPath.trim() : '';
  if (!env.isApiBaseConfigured) {
    throw new ApiConfigError(
      'Set VITE_API_BASE_URL in frontend/.env and restart the dev server before running a connectivity check.',
      API_ERROR_CODES.BASE_URL_NOT_CONFIGURED
    );
  }
  if (!normalizedPath) {
    throw new ApiConfigError(
      'Enter a verified FastAPI endpoint path (for example, /api/health) to test connectivity.',
      API_ERROR_CODES.ENDPOINT_PENDING_CONFIG
    );
  }
  const path = normalizeRequestUrl(normalizedPath);
  const startedAt = performance.now();
  const response = await apiClient.get(path);
  const latencyMs = Math.round(performance.now() - startedAt);
  return {
    status: response.status,
    statusText: response.statusText || 'OK',
    latencyMs,
    contentType: response.headers?.['content-type'] || 'unknown',
    url: `${env.apiBaseUrl}${path}`,
    data: response.data ?? null,
  };
}

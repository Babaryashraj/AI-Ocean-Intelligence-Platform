import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

function authHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function modelsFetch(path, token = null, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const response = await fetch(`${base}/api/v1/models${path}`, {
    ...options,
    headers: {
      Accept: 'application/json',
      'Content-Type': 'application/json',
      ...authHeader(token),
      ...options.headers,
    },
  });
  const body = await response.json().catch(() => ({}));
  if (!response.ok) {
    const err = new Error(formatFastApiErrorDetail(body, `Request failed (${response.status})`));
    err.status = response.status;
    err.data = body;
    throw err;
  }
  return body;
}

export const modelsOrchestrationService = {
  getInventory: (verifySha256 = false) =>
    modelsFetch(`/inventory?verify_sha256=${verifySha256 ? 'true' : 'false'}`),

  getReadiness: () => modelsFetch('/readiness'),

  probeModel: (modelKey, token) =>
    modelsFetch(`/${encodeURIComponent(modelKey)}/probe`, token, {
      method: 'POST',
    }),
};

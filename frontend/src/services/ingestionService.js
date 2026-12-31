import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

function authHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function ingestionFetch(path, token = null, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const response = await fetch(`${base}/api/v1/ingestion${path}`, {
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

export const ingestionService = {
  listSources: () => ingestionFetch('/sources'),

  createJob: (payload, token) =>
    ingestionFetch('/jobs', token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listJobs: (token, filters = {}) => {
    const qs = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== '' && v !== null && v !== undefined && v !== 'all')
    ).toString();
    return ingestionFetch(`/jobs${qs ? `?${qs}` : ''}`, token);
  },

  getJob: (jobId, token) => ingestionFetch(`/jobs/${encodeURIComponent(jobId)}`, token),

  retryJob: (jobId, token) =>
    ingestionFetch(`/jobs/${encodeURIComponent(jobId)}/retry`, token, {
      method: 'POST',
    }),

  listFailures: (token) => ingestionFetch('/failures', token),

  getSchedulerStatus: () => ingestionFetch('/scheduler'),

  configureScheduler: (payload, token) =>
    ingestionFetch('/scheduler/configure', token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  runSchedulerNow: (token) =>
    ingestionFetch('/scheduler/run-now', token, {
      method: 'POST',
    }),
};

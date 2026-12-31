import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

function authHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function portalFetch(path, token, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const response = await fetch(`${base}/api/v1/portal${path}`, {
    ...options,
    headers: {
      Accept: 'application/json',
      ...(isFormData ? {} : { 'Content-Type': 'application/json' }),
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

async function portalDownload(path, token, fallbackFilename) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const response = await fetch(`${base}/api/v1/portal${path}`, {
    method: 'GET',
    headers: authHeader(token),
  });
  if (!response.ok) {
    const errBody = await response.json().catch(() => ({}));
    throw new Error(formatFastApiErrorDetail(errBody, `Download failed (${response.status})`));
  }
  const blob = await response.blob();
  const url = URL.createObjectURL(blob);
  const anchor = document.createElement('a');
  anchor.href = url;
  anchor.download = fallbackFilename;
  document.body.appendChild(anchor);
  anchor.click();
  anchor.remove();
  URL.revokeObjectURL(url);
}

export const portalService = {
  getCategories: (token) => portalFetch('/categories', token),
  getDashboard: (token) => portalFetch('/dashboard', token),
  lookupLocation: (params, token) => {
    const qs = new URLSearchParams(
      Object.entries(params).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    ).toString();
    return portalFetch(`/location/lookup?${qs}`, token);
  },
  listIncidents: (token, filters = {}) => {
    const qs = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== '' && v !== null && v !== undefined)
    ).toString();
    return portalFetch(`/incidents${qs ? `?${qs}` : ''}`, token);
  },
  createIncident: (payload, token) =>
    portalFetch('/incidents', token, { method: 'POST', body: JSON.stringify(payload) }),
  getIncident: (id, token) => portalFetch(`/incidents/${encodeURIComponent(id)}`, token),
  submitIncident: (id, token) =>
    portalFetch(`/incidents/${encodeURIComponent(id)}/submit`, token, { method: 'POST' }),
  uploadAttachment: (incidentId, file, evidenceModule, token) => {
    const fd = new FormData();
    fd.append('file', file);
    if (evidenceModule) fd.append('evidence_module', evidenceModule);
    return portalFetch(`/incidents/${encodeURIComponent(incidentId)}/uploads`, token, {
      method: 'POST',
      body: fd,
    });
  },
  downloadAttachment: (attachmentId, filename, token) =>
    portalDownload(`/attachments/${encodeURIComponent(attachmentId)}/download`, token, filename || 'evidence'),
  analyzeAttachment: (incidentId, attachmentId, module, token) => {
    const qs = module ? `?module=${encodeURIComponent(module)}` : '';
    return portalFetch(
      `/incidents/${encodeURIComponent(incidentId)}/attachments/${encodeURIComponent(attachmentId)}/analyze${qs}`,
      token,
      { method: 'POST' }
    );
  },
  generateReport: (incidentId, token) =>
    portalFetch(`/incidents/${encodeURIComponent(incidentId)}/generate-report`, token, { method: 'POST' }),
  listReports: (token) => portalFetch('/reports', token),
  getReport: (reportId, token) => portalFetch(`/reports/${encodeURIComponent(reportId)}`, token),
  getReportVersions: (reportId, token) =>
    portalFetch(`/reports/${encodeURIComponent(reportId)}/versions`, token),
  editReport: (reportId, updates, changeNote, token) =>
    portalFetch(`/reports/${encodeURIComponent(reportId)}`, token, {
      method: 'PUT',
      body: JSON.stringify({ updates, change_note: changeNote }),
    }),
  confirmReportReview: (reportId, note, token) =>
    portalFetch(`/reports/${encodeURIComponent(reportId)}/review-confirm`, token, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),
  downloadReportPdf: (reportId, token) =>
    portalDownload(`/reports/${encodeURIComponent(reportId)}/pdf`, token, `environmental-report-${reportId}.pdf`),
  listNotifications: (token) => portalFetch('/notifications', token),
  markNotificationRead: (id, token) =>
    portalFetch(`/notifications/${encodeURIComponent(id)}/read`, token, { method: 'POST' }),
  markAllNotificationsRead: (token) =>
    portalFetch('/notifications/read-all', token, { method: 'POST' }),
};

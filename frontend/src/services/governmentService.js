import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

function authHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function govFetch(basePrefix, path, token, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const isFormData = typeof FormData !== 'undefined' && options.body instanceof FormData;
  const response = await fetch(`${base}${basePrefix}${path}`, {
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

export const governmentService = {
  getDashboard: (token) => govFetch('/api/v1/government', '/dashboard', token),

  listCases: (token, filters = {}) => {
    const qs = new URLSearchParams(
      Object.entries(filters).filter(([, v]) => v !== '' && v !== null && v !== undefined && v !== 'all')
    ).toString();
    return govFetch('/api/v1/government', `/incidents${qs ? `?${qs}` : ''}`, token);
  },

  getCaseDetail: (incidentId, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}`, token),

  manuallyRouteIncident: (incidentId, payload, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/route`, token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  acknowledgeCase: (incidentId, note, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/acknowledge`, token, {
      method: 'POST',
      body: JSON.stringify({ note }),
    }),

  assignCase: (incidentId, officerUserId, note, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/assign`, token, {
      method: 'POST',
      body: JSON.stringify({ officer_user_id: officerUserId, note: note || undefined }),
    }),

  transitionStatus: (incidentId, payload, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/status`, token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  setPriority: (incidentId, priority, reason, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/priority`, token, {
      method: 'POST',
      body: JSON.stringify({ priority, reason }),
    }),

  verifyEvidence: (incidentId, attachmentId, status, note, token) =>
    govFetch(
      '/api/v1/government',
      `/incidents/${encodeURIComponent(incidentId)}/evidence/${encodeURIComponent(attachmentId)}/verify`,
      token,
      { method: 'POST', body: JSON.stringify({ status, note }) }
    ),

  addRemark: (incidentId, remark, publicVisible, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/remarks`, token, {
      method: 'POST',
      body: JSON.stringify({ remark, public_visible: publicVisible }),
    }),

  recordAction: (incidentId, payload, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/actions`, token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  requestAdditionalEvidence: (incidentId, message, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/request-evidence`, token, {
      method: 'POST',
      body: JSON.stringify({ message }),
    }),

  uploadFieldEvidence: (incidentId, file, evidenceRole, caption, token) => {
    const fd = new FormData();
    fd.append('file', file);
    fd.append('evidence_role', evidenceRole || 'field_inspection');
    if (caption) fd.append('caption', caption);
    return govFetch('/api/v1/portal', `/incidents/${encodeURIComponent(incidentId)}/uploads`, token, {
      method: 'POST',
      body: fd,
    });
  },

  listAuditLogs: (token, limit = 100) =>
    govFetch('/api/v1/government', `/audit-logs?limit=${limit}`, token),

  listOfficers: (orgId, token) =>
    govFetch('/api/v1/identity', `/organizations/${encodeURIComponent(orgId)}/officers`, token),

  inviteOfficer: (orgId, payload, token) =>
    govFetch('/api/v1/identity', `/organizations/${encodeURIComponent(orgId)}/officers/invite`, token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  resendOfficerInvite: (orgId, officerUserId, token) =>
    govFetch(
      '/api/v1/identity',
      `/organizations/${encodeURIComponent(orgId)}/officers/${encodeURIComponent(officerUserId)}/resend-invitation`,
      token,
      { method: 'POST' }
    ),

  updateOfficer: (orgId, officerUserId, payload, token) =>
    govFetch(
      '/api/v1/identity',
      `/organizations/${encodeURIComponent(orgId)}/officers/${encodeURIComponent(officerUserId)}`,
      token,
      { method: 'PATCH', body: JSON.stringify(payload) }
    ),

  suspendOfficer: (orgId, officerUserId, reason, token) =>
    govFetch(
      '/api/v1/identity',
      `/organizations/${encodeURIComponent(orgId)}/officers/${encodeURIComponent(officerUserId)}/suspend`,
      token,
      { method: 'POST', body: JSON.stringify({ reason }) }
    ),

  reactivateOfficer: (orgId, officerUserId, token) =>
    govFetch(
      '/api/v1/identity',
      `/organizations/${encodeURIComponent(orgId)}/officers/${encodeURIComponent(officerUserId)}/activate`,
      token,
      { method: 'POST' }
    ),

  setOrganizationJurisdiction: (orgId, payload, token) =>
    govFetch('/api/v1/identity', `/organizations/${encodeURIComponent(orgId)}/jurisdiction`, token, {
      method: 'PUT',
      body: JSON.stringify(payload),
    }),

  getSubmissionAdapters: (token) =>
    govFetch('/api/v1/government', '/submission-adapters', token),

  prepareSubmissionPackage: (incidentId, adapterId, token) =>
    govFetch(
      '/api/v1/government',
      `/incidents/${encodeURIComponent(incidentId)}/submission-package?adapter_id=${encodeURIComponent(adapterId || 'cpgrams_manual')}`,
      token,
      { method: 'POST' }
    ),

  getResolutionReport: (incidentId, token) =>
    govFetch('/api/v1/government', `/incidents/${encodeURIComponent(incidentId)}/resolution-report`, token),

  retryNotification: (notificationId, token) =>
    govFetch('/api/v1/government', `/notifications/${encodeURIComponent(notificationId)}/retry`, token, {
      method: 'POST',
    }),
};

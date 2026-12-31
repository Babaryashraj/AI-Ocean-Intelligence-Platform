import { apiClient, ensureEndpointConfigured } from './apiClient.js';

const base = '/api/v1';

/**
 * Attach the ephemeral action token only for the single request.
 * Never persist tokens in localStorage, sessionStorage, URLs, or console logs.
 */
const auth = (token) => {
  const clean = typeof token === 'string' ? token.trim() : '';
  return clean ? { headers: { Authorization: `Bearer ${clean}` } } : {};
};

const requireBase = (label) => ensureEndpointConfigured('Environmental Intelligence', base, label);

export const intelligenceService = {
  getHealth: async () => {
    requireBase('intelligence health');
    return (await apiClient.get(`${base}/intelligence/health`)).data;
  },
  getModules: async () => {
    requireBase('intelligence modules');
    return (await apiClient.get(`${base}/intelligence/modules`)).data;
  },
  getDashboardSummary: async () => {
    requireBase('dashboard summary');
    return (await apiClient.get(`${base}/dashboard/summary`)).data;
  },
  assess: async (payload, token) => {
    requireBase('intelligence assess');
    return (await apiClient.post(`${base}/intelligence/assess`, payload, auth(token))).data;
  },
  createIncident: async (payload) => {
    requireBase('create incident');
    return (await apiClient.post(`${base}/incidents`, payload)).data;
  },
  listIncidents: async (limit = 100) => {
    requireBase('list incidents');
    return (await apiClient.get(`${base}/incidents`, { params: { limit } })).data;
  },
  getIncident: async (id, token) => {
    requireBase('get incident');
    return (await apiClient.get(`${base}/incidents/${encodeURIComponent(id)}`, auth(token))).data;
  },
  generateReport: async (id, token) => {
    requireBase('generate report');
    return (
      await apiClient.post(
        `${base}/incidents/${encodeURIComponent(id)}/generate-report`,
        {},
        { ...auth(token), timeout: 120000 }
      )
    ).data;
  },
  listReports: async (token, limit = 100) => {
    requireBase('list reports');
    return (await apiClient.get(`${base}/reports`, { ...auth(token), params: { limit } })).data;
  },
  getReport: async (id, token) => {
    requireBase('get report');
    return (await apiClient.get(`${base}/reports/${encodeURIComponent(id)}`, auth(token))).data;
  },
  getReportVersions: async (id, token) => {
    requireBase('report versions');
    return (await apiClient.get(`${base}/reports/${encodeURIComponent(id)}/versions`, auth(token))).data;
  },
  editReport: async (id, updates, token, changeNote = 'Human review edit') => {
    requireBase('edit report');
    return (
      await apiClient.put(
        `${base}/reports/${encodeURIComponent(id)}`,
        { updates, change_note: changeNote },
        auth(token)
      )
    ).data;
  },
  downloadPdf: async (id, token) => {
    requireBase('download report PDF');
    return (
      await apiClient.get(`${base}/reports/${encodeURIComponent(id)}/pdf`, {
        ...auth(token),
        responseType: 'blob',
      })
    ).data;
  },
  downloadEvidencePackage: async (id, token) => {
    requireBase('download evidence package');
    return (
      await apiClient.get(`${base}/reports/${encodeURIComponent(id)}/evidence-package`, {
        ...auth(token),
        responseType: 'blob',
      })
    ).data;
  },
  approve: async (id, note, token) => {
    requireBase('approve report');
    return (
      await apiClient.post(
        `${base}/reports/${encodeURIComponent(id)}/approve`,
        { approval_note: note },
        auth(token)
      )
    ).data;
  },
  getAuthorities: async () => {
    requireBase('authorities directory');
    return (await apiClient.get(`${base}/authorities`)).data;
  },
  getCases: async (token, limit = 100) => {
    requireBase('list government cases');
    return (await apiClient.get(`${base}/government-cases`, { ...auth(token), params: { limit } })).data;
  },
  getCase: async (id, token) => {
    requireBase('get government case');
    return (await apiClient.get(`${base}/government-cases/${encodeURIComponent(id)}`, auth(token))).data;
  },
  getCaseHistory: async (id, token) => {
    requireBase('case status history');
    return (
      await apiClient.get(`${base}/government-cases/${encodeURIComponent(id)}/history`, auth(token))
    ).data;
  },
  createCase: async (payload, token) => {
    requireBase('create government case');
    return (await apiClient.post(`${base}/government-cases`, payload, auth(token))).data;
  },
  updateCaseStatus: async (id, payload, token) => {
    requireBase('update case status');
    return (
      await apiClient.post(
        `${base}/government-cases/${encodeURIComponent(id)}/status`,
        payload,
        auth(token)
      )
    ).data;
  },
  recordSubmission: async (id, payload, token) => {
    requireBase('record manual submission');
    return (
      await apiClient.post(
        `${base}/reports/${encodeURIComponent(id)}/submit-manual`,
        payload,
        auth(token)
      )
    ).data;
  },
};

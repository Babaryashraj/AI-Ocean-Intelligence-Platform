import { env } from '../config/env.js';
import { formatFastApiErrorDetail } from './responseHandler.js';

function authHeader(token) {
  return token ? { Authorization: `Bearer ${token}` } : {};
}

async function guideFetch(path, token, options = {}) {
  const base = env.apiBaseUrl;
  if (!base) throw new Error('VITE_API_BASE_URL is not configured.');
  const response = await fetch(`${base}/api/v1/marineguide${path}`, {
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

export const marineGuideService = {
  getHealth: () => guideFetch('/health'),

  chat: (payload, token = null) =>
    guideFetch('/chat', token, {
      method: 'POST',
      body: JSON.stringify(payload),
    }),

  listConversations: (token) => guideFetch('/conversations', token),

  getConversation: (conversationId, token) =>
    guideFetch(`/conversations/${encodeURIComponent(conversationId)}`, token),

  deleteConversation: (conversationId, token) =>
    guideFetch(`/conversations/${encodeURIComponent(conversationId)}`, token, {
      method: 'DELETE',
    }),
};

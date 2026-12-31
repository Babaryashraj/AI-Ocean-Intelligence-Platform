/**
 * Schema-agnostic response & payload helpers for FastAPI integration.
 *
 * IMPORTANT:
 * - Does NOT assume unverified response field names (e.g., `results`, `items`, `predictions`).
 * - Does NOT generate mock or fallback scientific data.
 */

export function isEmptyValue(value) {
  if (value === null || value === undefined) return true;
  if (typeof value === 'string') return value.trim().length === 0;
  if (Array.isArray(value)) return value.length === 0;
  if (typeof Blob !== 'undefined' && value instanceof Blob) return value.size === 0;
  if (typeof value === 'object') {
    const proto = Object.getPrototypeOf(value);
    if (proto === Object.prototype || proto === null) {
      return Object.keys(value).length === 0;
    }
  }
  return false;
}

/**
 * Computes generic structural metadata about an API response without assuming
 * any domain-specific schema.
 */
export function inspectApiResponse(data) {
  const receivedAt = new Date().toISOString();

  if (isEmptyValue(data)) {
    return {
      kind: 'empty',
      isEmpty: true,
      itemCount: 0,
      receivedAt,
    };
  }

  if (Array.isArray(data)) {
    return {
      kind: 'list',
      isEmpty: false,
      itemCount: data.length,
      receivedAt,
    };
  }

  if (typeof Blob !== 'undefined' && data instanceof Blob) {
    return {
      kind: 'blob',
      isEmpty: false,
      itemCount: 1,
      receivedAt,
    };
  }

  if (typeof data === 'string') {
    return {
      kind: 'text',
      isEmpty: false,
      itemCount: 1,
      receivedAt,
    };
  }

  if (typeof data === 'object') {
    return {
      kind: 'object',
      isEmpty: false,
      itemCount: Object.keys(data).length,
      receivedAt,
    };
  }

  return {
    kind: 'primitive',
    isEmpty: false,
    itemCount: 1,
    receivedAt,
  };
}

/**
 * Formats FastAPI error payloads safely (including string `detail`,
 * Pydantic 422 validation arrays, or generic `message` fields).
 */
export function formatFastApiErrorDetail(data, fallback = 'Request failed with an unexpected server error.') {
  if (!data) return fallback;

  if (typeof data === 'string') {
    return data.trim() || fallback;
  }

  if (Array.isArray(data.detail)) {
    const messages = data.detail
      .map((item) => {
        if (typeof item === 'string') return item;
        if (item && typeof item === 'object') {
          const loc = Array.isArray(item.loc) ? item.loc.filter((part) => part !== 'body').join('.') : '';
          const msg = item.msg || item.message || JSON.stringify(item);
          return loc ? `${loc}: ${msg}` : msg;
        }
        return String(item);
      })
      .filter(Boolean);

    return messages.length > 0 ? messages.join('; ') : fallback;
  }

  if (typeof data.detail === 'string' && data.detail.trim()) {
    return data.detail.trim();
  }

  if (typeof data.message === 'string' && data.message.trim()) {
    return data.message.trim();
  }

  if (data.detail && typeof data.detail === 'object') {
    try {
      return JSON.stringify(data.detail);
    } catch {
      return fallback;
    }
  }

  return fallback;
}

/**
 * Resolves FastAPI `{param}` path templates (and legacy `:param` tokens)
 * with URL-encoded values. Throws an Error if a required placeholder value is missing.
 */
export function resolvePathTemplate(template, params = {}) {
  if (typeof template !== 'string' || !template.trim()) {
    throw new Error('Path template must be a non-empty string.');
  }

  return template.replace(/\{([^}]+)\}|:([A-Za-z0-9_]+)/g, (_, curlyKey, colonKey) => {
    const key = curlyKey || colonKey;
    const rawValue = params[key];

    if (rawValue === undefined || rawValue === null || String(rawValue).trim() === '') {
      const err = new Error(`Missing required path parameter "${key}" for template "${template}".`);
      err.code = 'INVALID_PATH_PARAM';
      err.isConfigError = false;
      throw err;
    }

    return encodeURIComponent(String(rawValue));
  });
}

/**
 * Builds a multipart/form-data payload for FastAPI UploadFile endpoints.
 * Do NOT manually set a `Content-Type` header when sending the returned FormData;
 * the browser will generate the correct `multipart/form-data; boundary=...` header.
 *
 * `fileFieldName` defaults to `'file'` and should match the verified FastAPI parameter name.
 */
export function buildMultipartPayload(file, fields = {}, fileFieldName = 'file') {
  const formData = new FormData();

  if (file !== undefined && file !== null) {
    formData.append(fileFieldName, file);
  }

  if (fields && typeof fields === 'object') {
    Object.entries(fields).forEach(([key, value]) => {
      if (value === undefined || value === null || value === '') return;

      if (Array.isArray(value)) {
        value.forEach((entry) => {
          if (entry !== undefined && entry !== null && entry !== '') {
            formData.append(key, typeof entry === 'object' && !(entry instanceof Blob) ? JSON.stringify(entry) : entry);
          }
        });
        return;
      }

      if (typeof value === 'object' && !(value instanceof Blob)) {
        formData.append(key, JSON.stringify(value));
      } else {
        formData.append(key, value);
      }
    });
  }

  return formData;
}

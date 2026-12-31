import { apiClient, ensureEndpointConfigured } from './apiClient.js';
import { buildMultipartPayload, resolvePathTemplate } from './responseHandler.js';

/**
 * Factory creating a standardized service wrapper for a FastAPI module.
 * All endpoint slots default to `null` (PENDING CONFIGURATION) so no unverified
 * API paths are invented.
 *
 * Supports FastAPI OpenAPI `{id}` path parameters (and legacy `:id` tokens)
 * as well as multipart/form-data uploads via FormData.
 */
export function createModuleService({ moduleName, endpoints = {}, fileFieldName = 'file', uploadTimeoutMs }) {
  const resolvedEndpoints = {
    list: endpoints.list ?? null,
    summary: endpoints.summary ?? null,
    detail: endpoints.detail ?? null,
    analyze: endpoints.analyze ?? null,
  };

  return {
    moduleName,
    endpoints: resolvedEndpoints,
    fileFieldName,
    isConfigured: Object.values(resolvedEndpoints).some(Boolean),

    async getSummary(params = {}, config = {}) {
      ensureEndpointConfigured(moduleName, resolvedEndpoints.summary, 'summary');
      const response = await apiClient.get(resolvedEndpoints.summary, { params, ...config });
      return response.data;
    },

    async listRecords(params = {}, config = {}) {
      ensureEndpointConfigured(moduleName, resolvedEndpoints.list, 'list');
      const response = await apiClient.get(resolvedEndpoints.list, { params, ...config });
      return response.data;
    },

    async getRecordById(id, config = {}) {
      ensureEndpointConfigured(moduleName, resolvedEndpoints.detail, 'detail');
      const url = resolvePathTemplate(resolvedEndpoints.detail, { id });
      const response = await apiClient.get(url, config);
      return response.data;
    },

    async submitAnalysis(payload, config = {}) {
      ensureEndpointConfigured(moduleName, resolvedEndpoints.analyze, 'analysis');
      const response = await apiClient.post(resolvedEndpoints.analyze, payload, config);
      return response.data;
    },

    /**
     * Submits a multipart/form-data upload to the module's configured `analyze` endpoint.
     * Leaves Content-Type unset so the browser attaches the correct multipart boundary.
     */
    async uploadAnalysis({ file, fields = {}, fieldName = fileFieldName, onUploadProgress, config = {} } = {}) {
      ensureEndpointConfigured(moduleName, resolvedEndpoints.analyze, 'upload');
      const formData = buildMultipartPayload(file, fields, fieldName);
      const response = await apiClient.post(resolvedEndpoints.analyze, formData, {
        ...(uploadTimeoutMs ? { timeout: uploadTimeoutMs } : {}),
        ...config,
        onUploadProgress,
      });
      return response.data;
    },
  };
}

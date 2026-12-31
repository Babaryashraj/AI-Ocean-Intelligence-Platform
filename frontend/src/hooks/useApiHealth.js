import { useCallback, useEffect, useState } from 'react';
import { env } from '../config/env.js';
import { probeConfiguredEndpoint } from '../services/apiClient.js';
import { HEALTH_ENDPOINT, healthService } from '../services/healthService.js';

/**
 * Manages FastAPI health connectivity checks using the verified `GET /api/health`
 * endpoint by default (while still allowing a custom verified path to be tested).
 */
export function useApiHealth(initialPath = HEALTH_ENDPOINT) {
  const [probePath, setProbePath] = useState(initialPath || HEALTH_ENDPOINT);
  const [result, setResult] = useState(null);
  const [error, setError] = useState(null);
  const [isChecking, setIsChecking] = useState(false);

  const runProbe = useCallback(async (overridePath) => {
    const rawTarget = typeof overridePath === 'string' ? overridePath : probePath;
    const targetPath = (rawTarget || '').trim();
    const normalized = targetPath ? (targetPath.startsWith('/') ? targetPath : `/${targetPath}`) : '';

    setIsChecking(true);
    setError(null);
    setResult(null);

    try {
      const response =
        normalized === HEALTH_ENDPOINT
          ? await healthService.check()
          : await probeConfiguredEndpoint(targetPath);
      setResult(response);
      return response;
    } catch (err) {
      setError(err);
      return null;
    } finally {
      setIsChecking(false);
    }
  }, [probePath]);

  useEffect(() => {
    setError(null);
    setResult(null);
  }, [probePath]);

  return {
    isBaseConfigured: env.isApiBaseConfigured,
    apiBaseUrl: env.apiBaseUrl,
    probePath,
    setProbePath,
    result,
    error,
    isChecking,
    runProbe,
  };
}

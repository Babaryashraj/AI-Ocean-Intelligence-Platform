import { useCallback, useEffect, useRef, useState } from 'react';
import { API_ERROR_CODES } from '../services/apiClient.js';
import { inspectApiResponse } from '../services/responseHandler.js';

/**
 * Standardized async state hook for FastAPI module requests.
 * Schema-agnostic: inspects generic shape (`empty`, `list`, `object`, `blob`, `text`)
 * without assuming unverified domain field names.
 *
 * States:
 *  - 'idle'
 *  - 'loading'
 *  - 'pending-config' (endpoint or VITE_API_BASE_URL not configured yet)
 *  - 'empty'          (API responded with empty payload/array)
 *  - 'ready'          (non-empty response received; exposed via both `isReady` and `isSuccess`)
 *  - 'error'          (network/timeout/HTTP/validation error)
 */
export function useAsyncState(asyncFn, { immediate = true, deps = [] } = {}) {
  const [status, setStatus] = useState(immediate ? 'loading' : 'idle');
  const [data, setData] = useState(null);
  const [error, setError] = useState(null);
  const [meta, setMeta] = useState(null);

  const asyncFnRef = useRef(asyncFn);
  const requestIdRef = useRef(0);
  const mountedRef = useRef(true);

  useEffect(() => {
    asyncFnRef.current = asyncFn;
  }, [asyncFn]);

  useEffect(() => {
    mountedRef.current = true;
    return () => {
      mountedRef.current = false;
    };
  }, []);

  const reset = useCallback(() => {
    requestIdRef.current += 1;
    setStatus('idle');
    setData(null);
    setError(null);
    setMeta(null);
  }, []);

  const execute = useCallback(async (...args) => {
    const requestId = ++requestIdRef.current;
    setStatus('loading');
    setError(null);

    try {
      const result = await asyncFnRef.current(...args);

      if (!mountedRef.current || requestId !== requestIdRef.current) {
        return null;
      }

      const responseMeta = inspectApiResponse(result);
      setData(result);
      setMeta(responseMeta);
      setStatus(responseMeta.isEmpty ? 'empty' : 'ready');
      return result;
    } catch (err) {
      if (!mountedRef.current || requestId !== requestIdRef.current) {
        return null;
      }

      if (err?.isCanceled || err?.code === API_ERROR_CODES.REQUEST_CANCELED) {
        setStatus((prev) => (prev === 'loading' ? 'idle' : prev));
        return null;
      }

      if (
        err?.isConfigError ||
        err?.code === API_ERROR_CODES.ENDPOINT_PENDING_CONFIG ||
        err?.code === API_ERROR_CODES.BASE_URL_NOT_CONFIGURED
      ) {
        setStatus('pending-config');
        setError(err);
      } else {
        setStatus('error');
        setError(err);
      }
      setData(null);
      setMeta(null);
      return null;
    }
  }, []);

  useEffect(() => {
    if (immediate) {
      execute();
    }
    // eslint-disable-next-line react-hooks/exhaustive-deps
  }, deps);

  return {
    status,
    data,
    error,
    meta,
    isIdle: status === 'idle',
    isLoading: status === 'loading',
    isPendingConfig: status === 'pending-config',
    isEmpty: status === 'empty',
    isError: status === 'error',
    isReady: status === 'ready',
    isSuccess: status === 'ready',
    execute,
    reset,
  };
}

import { useEffect, useMemo, useState } from 'react';
import { Check, Copy, Download } from 'lucide-react';
import { Badge } from './Badge.jsx';

/**
 * Schema-agnostic viewer for actual FastAPI response payloads.
 * Renders JSON, text, or Blob responses verbatim without assuming
 * undocumented field names or fabricating derived metrics.
 */
export function ResponseViewer({
  data,
  meta = null,
  title = 'FastAPI Response Payload',
}) {
  const [copied, setCopied] = useState(false);
  const [blobUrl, setBlobUrl] = useState(null);

  const isBlob = typeof Blob !== 'undefined' && data instanceof Blob;
  const isImageBlob = isBlob && (data.type || '').startsWith('image/');

  useEffect(() => {
    if (!isBlob) {
      setBlobUrl(null);
      return undefined;
    }

    const url = URL.createObjectURL(data);
    setBlobUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [data, isBlob]);

  const formattedText = useMemo(() => {
    if (isBlob) return '';
    if (typeof data === 'string') return data;
    try {
      return JSON.stringify(data, null, 2);
    } catch {
      return String(data);
    }
  }, [data, isBlob]);

  const handleCopy = async () => {
    if (!formattedText || !navigator?.clipboard?.writeText) return;
    try {
      await navigator.clipboard.writeText(formattedText);
      setCopied(true);
      window.setTimeout(() => setCopied(false), 1800);
    } catch {
      // Clipboard unavailable in restricted browser contexts
    }
  };

  return (
    <div className="flex h-full flex-col gap-3">
      <div className="flex flex-wrap items-center justify-between gap-2">
        <div className="flex flex-wrap items-center gap-2">
          <span className="text-xs font-medium text-teal-300">{title}</span>
          {meta?.kind ? (
            <Badge variant="teal" size="sm">
              {meta.kind}
              {meta.kind === 'list' ? ` (${meta.itemCount})` : ''}
              {meta.kind === 'object' ? ` (${meta.itemCount} keys)` : ''}
            </Badge>
          ) : null}
        </div>

        <div className="flex items-center gap-2">
          {meta?.receivedAt ? (
            <span className="font-mono text-[10px] text-ice-400">
              {new Date(meta.receivedAt).toLocaleTimeString()}
            </span>
          ) : null}

          {!isBlob && formattedText ? (
            <button
              type="button"
              onClick={handleCopy}
              className="inline-flex items-center gap-1 rounded border border-ocean-600 bg-ocean-900 px-2 py-1 text-[11px] font-medium text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300"
            >
              {copied ? (
                <>
                  <Check className="h-3 w-3 text-teal-400" aria-hidden="true" />
                  Copied
                </>
              ) : (
                <>
                  <Copy className="h-3 w-3" aria-hidden="true" />
                  Copy
                </>
              )}
            </button>
          ) : null}
        </div>
      </div>

      {isBlob ? (
        <div className="space-y-3 rounded-md border border-ocean-700 bg-ocean-900 p-3">
          {isImageBlob && blobUrl ? (
            <img
              src={blobUrl}
              alt="Backend response output"
              className="max-h-[320px] w-full rounded object-contain bg-ocean-950"
            />
          ) : null}
          <div className="flex flex-wrap items-center justify-between gap-2 text-xs text-ice-300">
            <span className="font-mono text-[11px]">
              {data.type || 'application/octet-stream'} · {(data.size / 1024).toFixed(1)} KB
            </span>
            {blobUrl ? (
              <a
                href={blobUrl}
                download="response-output"
                className="inline-flex items-center gap-1 rounded border border-ocean-600 bg-ocean-800 px-2 py-1 text-[11px] font-medium text-cyan-300 hover:border-cyan-500/40"
              >
                <Download className="h-3 w-3" aria-hidden="true" />
                Download Output
              </a>
            ) : null}
          </div>
        </div>
      ) : (
        <pre className="max-h-[360px] w-full overflow-auto rounded-md border border-ocean-700 bg-ocean-950 p-3.5 font-mono text-[11px] leading-relaxed text-ice-100 whitespace-pre-wrap break-words">
          {formattedText}
        </pre>
      )}
    </div>
  );
}

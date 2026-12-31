import { useState } from 'react';
import { ChevronDown, ChevronUp, Code2, Info, ScanSearch } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { EmptyState } from '../ui/EmptyState.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatNumber(value, digits = 2) {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toFixed(digits)
    : '—';
}

function formatBbox(bbox) {
  if (!Array.isArray(bbox) || bbox.length !== 4) return '—';
  const [x1, y1, x2, y2] = bbox;
  return `[${formatNumber(x1)}, ${formatNumber(y1)}, ${formatNumber(x2)}, ${formatNumber(y2)}]`;
}

function formatConfidence(confidence) {
  if (typeof confidence !== 'number' || !Number.isFinite(confidence)) {
    return { pct: null, raw: '—', widthPct: 0 };
  }
  const pct = confidence * 100;
  return {
    pct: `${pct.toFixed(2)}%`,
    raw: confidence.toFixed(4),
    widthPct: Math.max(0, Math.min(100, pct)),
  };
}

/**
 * Renders the verified FastAPI response from POST /api/marine-debris/detect:
 * {
 *   model: string,
 *   image_size: [width, height],
 *   detections: [{ class_id, class_name, confidence, bbox: [x1, y1, x2, y2] }],
 *   detection_count: number
 * }
 *
 * Does NOT invent annotated image URLs or draw simulated overlays.
 */
export function DebrisDetectionResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructuredPayload =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    (Array.isArray(data.detections) || typeof data.detection_count === 'number');

  if (!isStructuredPayload) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/marine-debris/detect"
      />
    );
  }

  const detections = Array.isArray(data.detections) ? data.detections : [];
  const detectionCount =
    typeof data.detection_count === 'number' ? data.detection_count : detections.length;
  const hasImageSize =
    Array.isArray(data.image_size) &&
    data.image_size.length === 2 &&
    typeof data.image_size[0] === 'number' &&
    typeof data.image_size[1] === 'number';

  return (
    <div className="space-y-4">
      {/* Verified Model & Summary Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Detection Count</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold text-cyan-300 tabular-nums">
              {detectionCount}
            </span>
            <Badge variant={detectionCount > 0 ? 'teal' : 'neutral'} size="sm">
              {detectionCount === 1 ? 'object' : 'objects'}
            </Badge>
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Model</div>
          <div className="mt-1.5 text-xs font-medium leading-snug text-ice-100">
            {data.model || '—'}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Image Size (W × H)</div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-ice-100 tabular-nums">
            {hasImageSize ? `${data.image_size[0]} × ${data.image_size[1]} px` : '—'}
          </div>
          {typeof data.inference_time_ms === 'number' ? (
            <div className="mt-0.5 font-mono text-[10px] text-ice-400 tabular-nums">
              Inference: {data.inference_time_ms.toFixed(1)} ms
            </div>
          ) : null}
        </div>
      </div>

      {/* Annotated Image Preview (only rendered if backend actually returned it) */}
      {data.annotated_image ? (
        <div className="overflow-hidden rounded-md border border-ocean-700 bg-ocean-950">
          <div className="flex items-center justify-between border-b border-ocean-700/80 bg-ocean-900/80 px-3 py-1.5 text-[11px] font-medium text-cyan-300">
            <span>Annotated Detection Output (Backend-Rendered)</span>
            <span className="font-mono text-ice-400">{detectionCount} boxes</span>
          </div>
          <img
            src={data.annotated_image}
            alt="Marine debris annotated detection output"
            className="max-h-[420px] w-full object-contain p-2"
          />
        </div>
      ) : (
        <div className="flex items-start gap-2 rounded-md border border-ocean-700 bg-ocean-900/60 px-3 py-2 text-[11px] text-ice-300">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
          <span>
            Coordinates only: the backend returned JSON bounding boxes without an annotated image. Bounding boxes are not drawn client-side.
          </span>
        </div>
      )}

      {/* Detections Table */}
      {detections.length === 0 ? (
        <EmptyState
          icon={ScanSearch}
          title="No marine debris detected"
          description="The model returned zero detections for the uploaded image."
          compact
        />
      ) : (
        <div className="overflow-x-auto rounded-md border border-ocean-700">
          <table className="w-full min-w-[540px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-ocean-700 bg-ocean-900 text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">Class</th>
                <th className="px-3 py-2">Class ID</th>
                <th className="px-3 py-2">Confidence</th>
                <th className="px-3 py-2">Bounding Box [x1, y1, x2, y2]</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ocean-700/70 bg-ocean-850">
              {detections.map((det, idx) => {
                const conf = formatConfidence(det?.confidence);
                return (
                  <tr
                    key={`${det?.class_id ?? 'c'}-${idx}-${Array.isArray(det?.bbox) ? det.bbox.join('-') : idx}`}
                    className="hover:bg-ocean-800/70"
                  >
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-400 tabular-nums">
                      {idx + 1}
                    </td>
                    <td className="px-3 py-2.5">
                      <Badge variant="cyan" size="sm">
                        {det?.class_name ?? '—'}
                      </Badge>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-300 tabular-nums">
                      {typeof det?.class_id === 'number' ? det.class_id : '—'}
                    </td>
                    <td className="px-3 py-2.5">
                      {conf.pct ? (
                        <div className="flex min-w-[130px] flex-col gap-1">
                          <div className="flex items-center justify-between gap-2 font-mono text-[11px] tabular-nums">
                            <span className="font-medium text-teal-300">{conf.pct}</span>
                            <span className="text-ice-400">{conf.raw}</span>
                          </div>
                          <div className="h-1.5 w-full overflow-hidden rounded-full bg-ocean-900">
                            <div
                              className="h-full bg-teal-400"
                              style={{ width: `${conf.widthPct}%` }}
                            />
                          </div>
                        </div>
                      ) : (
                        <span className="font-mono text-[11px] text-ice-400">—</span>
                      )}
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-200 tabular-nums whitespace-nowrap">
                      {formatBbox(det?.bbox)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      {/* Collapsible Raw JSON Payload */}
      <div className="border-t border-ocean-700/70 pt-3">
        <button
          type="button"
          onClick={() => setShowRaw((prev) => !prev)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ice-300 transition-colors hover:text-cyan-300"
        >
          <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
          {showRaw ? 'Hide Raw JSON Response' : 'Show Raw JSON Response'}
          {showRaw ? (
            <ChevronUp className="h-3.5 w-3.5" aria-hidden="true" />
          ) : (
            <ChevronDown className="h-3.5 w-3.5" aria-hidden="true" />
          )}
        </button>

        {showRaw ? (
          <div className="mt-3">
            <ResponseViewer
              data={data}
              meta={meta}
              title="Raw JSON from POST /api/marine-debris/detect"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

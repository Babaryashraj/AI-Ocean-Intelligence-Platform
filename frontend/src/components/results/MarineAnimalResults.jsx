import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Code2, Fish } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { EmptyState } from '../ui/EmptyState.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatBbox(bbox) {
  if (!Array.isArray(bbox) || bbox.length !== 4) return '—';
  return `[${bbox.map((v) => (typeof v === 'number' ? v.toFixed(1) : '—')).join(', ')}]`;
}

/**
 * Renders the FastAPI response from POST /api/v1/marine-animals/detect
 * (FathomNet 2025 MBARI Benthic Supercategory Detector — YOLO11x, 29 classes).
 */
export function MarineAnimalResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructured =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    (Array.isArray(data.detections) || typeof data.detection_count === 'number');

  if (!isStructured) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/v1/marine-animals/detect"
      />
    );
  }

  const detections = Array.isArray(data.detections) ? data.detections : [];
  const count = typeof data.detection_count === 'number' ? data.detection_count : detections.length;

  return (
    <div className="space-y-4">
      {data.warning ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/40 bg-amber-500/10 px-3.5 py-2.5 text-xs text-amber-100"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <span>{data.warning}</span>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-3">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Detections</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold text-teal-300 tabular-nums">
              {count}
            </span>
            <Badge variant={count > 0 ? 'teal' : 'neutral'} size="sm">
              {count === 1 ? 'animal' : 'animals'}
            </Badge>
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Model &amp; License</div>
          <div className="mt-1.5 text-xs font-medium text-ice-100">
            {data.model || '—'}
          </div>
          {data.license ? (
            <div className="mt-0.5 font-mono text-[10px] text-cyan-300">{data.license}</div>
          ) : null}
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Image Size &amp; Latency</div>
          <div className="mt-1.5 font-mono text-sm font-semibold text-ice-100 tabular-nums">
            {Array.isArray(data.image_size) ? `${data.image_size[0]} × ${data.image_size[1]} px` : '—'}
          </div>
          {typeof data.inference_time_ms === 'number' ? (
            <div className="mt-0.5 font-mono text-[10px] text-ice-400 tabular-nums">
              {data.inference_time_ms.toFixed(1)} ms
            </div>
          ) : null}
        </div>
      </div>

      {data.annotated_image ? (
        <div className="overflow-hidden rounded-md border border-ocean-700 bg-ocean-950">
          <div className="flex items-center justify-between border-b border-ocean-700/80 bg-ocean-900/80 px-3 py-1.5 text-[11px] font-medium text-teal-300">
            <span>Annotated Detection Output (Backend-Rendered)</span>
            <span className="font-mono text-ice-400">{count} boxes</span>
          </div>
          <img
            src={data.annotated_image}
            alt="Marine animal annotated detection output"
            className="max-h-[420px] w-full object-contain p-2"
          />
        </div>
      ) : null}

      {detections.length === 0 ? (
        <EmptyState
          icon={Fish}
          title="No supported marine animals detected"
          description="Try a deep-sea benthic ROV image containing one of the 29 supported MBARI supercategories."
          compact
        />
      ) : (
        <div className="overflow-x-auto rounded-md border border-ocean-700">
          <table className="w-full min-w-[540px] border-collapse text-left text-xs">
            <thead>
              <tr className="border-b border-ocean-700 bg-ocean-900 text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
                <th className="px-3 py-2">#</th>
                <th className="px-3 py-2">Supercategory</th>
                <th className="px-3 py-2">Class ID</th>
                <th className="px-3 py-2">Confidence</th>
                <th className="px-3 py-2">Bounding Box [x1, y1, x2, y2]</th>
              </tr>
            </thead>
            <tbody className="divide-y divide-ocean-700/70 bg-ocean-850">
              {detections.map((det, idx) => {
                const pct = typeof det?.confidence === 'number' ? det.confidence * 100 : 0;
                return (
                  <tr key={`${det?.class_id ?? 'c'}-${idx}`} className="hover:bg-ocean-800/70">
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-400">{idx + 1}</td>
                    <td className="px-3 py-2.5">
                      <Badge variant="teal" size="sm">{det?.class_name ?? '—'}</Badge>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-300">{det?.class_id ?? '—'}</td>
                    <td className="px-3 py-2.5">
                      <div className="flex min-w-[120px] flex-col gap-1">
                        <span className="font-mono text-[11px] text-teal-300 tabular-nums">
                          {pct.toFixed(2)}%
                        </span>
                        <div className="h-1.5 w-full overflow-hidden rounded-full bg-ocean-900">
                          <div className="h-full bg-teal-400" style={{ width: `${Math.min(100, Math.max(0, pct))}%` }} />
                        </div>
                      </div>
                    </td>
                    <td className="px-3 py-2.5 font-mono text-[11px] text-ice-200 whitespace-nowrap">
                      {formatBbox(det?.bbox)}
                    </td>
                  </tr>
                );
              })}
            </tbody>
          </table>
        </div>
      )}

      <div className="border-t border-ocean-700/70 pt-3">
        <button
          type="button"
          onClick={() => setShowRaw((prev) => !prev)}
          className="inline-flex items-center gap-1.5 text-xs font-medium text-ice-300 hover:text-cyan-300"
        >
          <Code2 className="h-3.5 w-3.5" aria-hidden="true" />
          {showRaw ? 'Hide Raw JSON Response' : 'Show Raw JSON Response'}
          {showRaw ? <ChevronUp className="h-3.5 w-3.5" /> : <ChevronDown className="h-3.5 w-3.5" />}
        </button>
        {showRaw ? (
          <div className="mt-3">
            <ResponseViewer
              data={data}
              meta={meta}
              title="Raw JSON from POST /api/v1/marine-animals/detect"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

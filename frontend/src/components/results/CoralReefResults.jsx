import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Code2, Info, Layers } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { EmptyState } from '../ui/EmptyState.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatInteger(value) {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toLocaleString('en-US')
    : '—';
}

function formatPair(pair) {
  if (
    !Array.isArray(pair) ||
    pair.length !== 2 ||
    typeof pair[0] !== 'number' ||
    typeof pair[1] !== 'number'
  ) {
    return '—';
  }
  return `${pair[0]} × ${pair[1]}`;
}

function formatPercent(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return { text: '—', widthPct: 0 };
  }
  return {
    text: `${value.toFixed(2)}%`,
    widthPct: Math.max(0, Math.min(100, value)),
  };
}

/**
 * Renders the verified FastAPI response from POST /api/coral-reef/segment:
 * {
 *   model: string,
 *   image_size: [width, height],
 *   mask_size: [dim1, dim2],
 *   unique_predicted_classes: number,
 *   segmentation: [{ class_id, class_name, pixel_count, percentage }],
 *   warning: string
 * }
 *
 * Does NOT fabricate colored masks, segmentation overlays, or class labels.
 */
export function CoralReefResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructuredPayload =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    (Array.isArray(data.segmentation) || typeof data.unique_predicted_classes === 'number');

  if (!isStructuredPayload) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/coral-reef/segment"
      />
    );
  }

  const classes = Array.isArray(data.segmentation) ? data.segmentation : [];
  const uniqueCount =
    typeof data.unique_predicted_classes === 'number' &&
    Number.isFinite(data.unique_predicted_classes)
      ? data.unique_predicted_classes
      : classes.length;

  return (
    <div className="space-y-4">
      {/* Backend Validation Warning */}
      {data.warning ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/12 px-3.5 py-3"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <div className="min-w-0">
            <div className="text-xs font-semibold text-amber-200">
              Validation Warning
            </div>
            <p className="mt-0.5 text-xs leading-relaxed text-amber-100/90">
              {data.warning}
            </p>
          </div>
        </div>
      ) : null}

      {/* Model, Dimensions & Class Count Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5 sm:col-span-2">
          <div className="text-[11px] font-medium text-ice-400">Model</div>
          <div className="mt-1 text-xs font-semibold leading-snug text-ice-100 sm:text-sm">
            {data.model || '—'}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Unique Classes</div>
          <div className="mt-1 flex items-baseline gap-2">
            <span className="font-mono text-2xl font-semibold text-teal-300 tabular-nums">
              {uniqueCount}
            </span>
            <Badge variant={uniqueCount > 0 ? 'teal' : 'neutral'} size="sm">
              {uniqueCount === 1 ? 'class' : 'classes'}
            </Badge>
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Image Size (W × H)</div>
          <div className="mt-1 font-mono text-sm font-semibold text-ice-100 tabular-nums">
            {formatPair(data.image_size)}
          </div>
          {Array.isArray(data.mask_size) && data.mask_size.length === 2 ? (
            <div className="mt-0.5 font-mono text-[10px] text-ice-400 tabular-nums">
              Mask size: {formatPair(data.mask_size)}
            </div>
          ) : null}
        </div>
      </div>

      {/* Optional Colorized Segmentation Mask */}
      {data.mask_image ? (
        <div className="overflow-hidden rounded-md border border-ocean-700 bg-ocean-950">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ocean-700/80 bg-ocean-900/80 px-3 py-1.5 text-[11px]">
            <span className="font-medium text-cyan-300">Predicted Semantic Mask (Backend-Rendered)</span>
            {typeof data.inference_time_ms === 'number' ? (
              <span className="font-mono text-ice-400 tabular-nums">
                {data.inference_time_ms.toFixed(1)} ms
              </span>
            ) : null}
          </div>
          <img
            src={data.mask_image}
            alt="Coral reef semantic segmentation mask"
            className="max-h-[380px] w-full object-contain p-2 bg-ocean-950"
          />
        </div>
      ) : (
        <div className="flex items-start gap-2 rounded-md border border-ocean-700 bg-ocean-900/60 px-3 py-2 text-[11px] text-ice-300">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
          <span>
            Class distribution only: this response did not include a segmentation mask image.
          </span>
        </div>
      )}

      {/* Segmentation Class Breakdown */}
      {classes.length === 0 ? (
        <EmptyState
          icon={Layers}
          title="No segmentation classes returned"
          description="The backend returned an empty segmentation array for the uploaded image."
          compact
        />
      ) : (
        <div className="space-y-2.5 rounded-md border border-ocean-700 bg-ocean-900/70 p-3.5">
          <div className="flex items-center justify-between text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
            <span>Predicted Class Distribution</span>
            <span className="font-mono normal-case text-ice-400">
              {classes.length} row{classes.length === 1 ? '' : 's'}
            </span>
          </div>

          <div className="divide-y divide-ocean-700/70">
            {classes.map((item, idx) => {
              const pct = formatPercent(item?.percentage);
              return (
                <div
                  key={`${item?.class_id ?? 'cls'}-${idx}`}
                  className="space-y-2 py-2.5 first:pt-1 last:pb-0"
                >
                  <div className="flex flex-wrap items-center justify-between gap-2 text-xs">
                    <div className="flex min-w-0 flex-wrap items-center gap-2">
                      {item?.color ? (
                        <span
                          className="h-2.5 w-2.5 shrink-0 rounded-sm border border-ocean-600"
                          style={{ backgroundColor: item.color }}
                          aria-hidden="true"
                        />
                      ) : null}
                      <Badge variant="cyan" size="sm">
                        {item?.class_name ?? '—'}
                      </Badge>
                      <span className="font-mono text-[11px] text-ice-400 tabular-nums">
                        ID: {typeof item?.class_id === 'number' ? item.class_id : '—'}
                      </span>
                    </div>

                    <div className="flex items-center gap-3 font-mono text-[11px] tabular-nums">
                      <span className="text-ice-300">
                        {formatInteger(item?.pixel_count)} px
                      </span>
                      <span className="min-w-[56px] text-right font-semibold text-teal-300">
                        {pct.text}
                      </span>
                    </div>
                  </div>

                  <div className="h-2 w-full overflow-hidden rounded-full bg-ocean-950">
                    <div
                      className="h-full bg-cyan-400 transition-[width] duration-200"
                      style={{ width: `${pct.widthPct}%` }}
                    />
                  </div>
                </div>
              );
            })}
          </div>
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
              title="Raw JSON from POST /api/coral-reef/segment"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Code2, Info } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatProbability(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return { pct: '—', raw: '—', widthPct: 0 };
  }
  const pct = value * 100;
  return {
    pct: `${pct.toFixed(2)}%`,
    raw: value.toFixed(4),
    widthPct: Math.max(0, Math.min(100, pct)),
  };
}

/**
 * Renders the verified FastAPI response from POST /api/hab/detect:
 * {
 *   model: string,
 *   prediction: "HAB" | "NON-HAB" | string,
 *   hab_probability: number,
 *   non_hab_probability: number,
 *   input_bands: number,
 *   image_size: string,
 *   warning: string
 * }
 *
 * Never hardcodes probabilities, maps, or scientific results.
 */
export function HabDetectionResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructuredPayload =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    (typeof data.prediction === 'string' ||
      typeof data.hab_probability === 'number' ||
      typeof data.non_hab_probability === 'number');

  if (!isStructuredPayload) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/hab/detect"
      />
    );
  }

  const habProb = formatProbability(data.hab_probability);
  const nonHabProb = formatProbability(data.non_hab_probability);
  const isHab = typeof data.prediction === 'string' && data.prediction.toUpperCase() === 'HAB';

  return (
    <div className="space-y-4">
      {/* Scientific Field-Validation Warning */}
      {data.warning ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/12 px-3.5 py-3"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <div className="min-w-0">
            <div className="text-xs font-semibold text-amber-200">
              Field Validation Warning
            </div>
            <p className="mt-0.5 text-xs leading-relaxed text-amber-100/90">
              {data.warning}
            </p>
          </div>
        </div>
      ) : null}

      {/* Prediction & Metadata Strip */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Prediction</div>
          <div className="mt-1.5">
            {data.prediction ? (
              <Badge variant={isHab ? 'amber' : 'teal'} size="md">
                {data.prediction}
              </Badge>
            ) : (
              <span className="font-mono text-sm text-ice-400">—</span>
            )}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Model</div>
          <div className="mt-1.5 text-xs font-medium leading-snug text-ice-100">
            {data.model || '—'}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Input Bands</div>
          <div className="mt-1.5 font-mono text-base font-semibold text-ice-100 tabular-nums">
            {typeof data.input_bands === 'number' && Number.isFinite(data.input_bands)
              ? data.input_bands
              : '—'}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Image Dimensions</div>
          <div className="mt-1.5 font-mono text-base font-semibold text-ice-100 tabular-nums">
            {data.image_size || '—'}
          </div>
        </div>
      </div>

      {/* Class Probabilities */}
      <div className="space-y-3 rounded-md border border-ocean-700 bg-ocean-900/80 p-3.5">
        <div className="text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
          Classification Probabilities
        </div>

        <div className="space-y-2.5">
          <div className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-amber-200">HAB Probability</span>
              <span className="font-mono tabular-nums">
                <span className="font-semibold text-amber-200">{habProb.pct}</span>
                <span className="ml-2 text-[11px] text-ice-400">({habProb.raw})</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-ocean-950">
              <div
                className="h-full bg-amber-400 transition-[width] duration-200"
                style={{ width: `${habProb.widthPct}%` }}
              />
            </div>
          </div>

          <div className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-teal-300">NON-HAB Probability</span>
              <span className="font-mono tabular-nums">
                <span className="font-semibold text-teal-300">{nonHabProb.pct}</span>
                <span className="ml-2 text-[11px] text-ice-400">({nonHabProb.raw})</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-ocean-950">
              <div
                className="h-full bg-teal-400 transition-[width] duration-200"
                style={{ width: `${nonHabProb.widthPct}%` }}
              />
            </div>
          </div>
        </div>
      </div>

      {/* Geospatial & Timing Strip */}
      {data.geospatial?.bounds_wgs84 || typeof data.inference_time_ms === 'number' ? (
        <div className="flex flex-wrap items-center justify-between gap-2 rounded-md border border-ocean-700 bg-ocean-900/60 px-3 py-2 font-mono text-[11px] text-ice-300">
          <span>
            {data.geospatial?.crs ? `CRS: ${data.geospatial.crs}` : 'CRS: Unknown'}
            {data.geospatial?.bounds_wgs84
              ? ` · WGS84 [${data.geospatial.bounds_wgs84.south}, ${data.geospatial.bounds_wgs84.west}] to [${data.geospatial.bounds_wgs84.north}, ${data.geospatial.bounds_wgs84.east}]`
              : ''}
          </span>
          {typeof data.inference_time_ms === 'number' ? (
            <span className="text-ice-400 tabular-nums">
              {data.inference_time_ms.toFixed(1)} ms
            </span>
          ) : null}
        </div>
      ) : null}

      {/* Honest Classification-Only Notice */}
      <div className="flex items-start gap-2 rounded-md border border-ocean-700 bg-ocean-900/60 px-3 py-2 text-[11px] text-ice-300">
        <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
        <span>
          Patch-level classification only: this endpoint returns probabilities and metadata without bloom boundary maps or spatial masks.
        </span>
      </div>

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
              title="Raw JSON from POST /api/hab/detect"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Code2, Info } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatInteger(value) {
  return typeof value === 'number' && Number.isFinite(value)
    ? value.toLocaleString('en-US')
    : '—';
}

function formatPercent(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  return `${value.toFixed(4)}%`;
}

function formatProbability(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) return '—';
  return `${value.toFixed(4)} (${(value * 100).toFixed(2)}%)`;
}

/**
 * Renders the verified FastAPI response from POST /api/oil-spill/detect:
 * {
 *   model: string,
 *   classes: string[],
 *   tile_count: number,
 *   valid_pixels: number,
 *   nodata_pixels: number,
 *   predicted_oil_pixels: number,
 *   predicted_oil_percent: number,
 *   mean_oil_probability: number,
 *   warning: string
 * }
 *
 * Never hardcodes sample numbers and never fabricates spill polygons or maps.
 */
export function OilSpillResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructuredPayload =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    (typeof data.model === 'string' ||
      typeof data.tile_count === 'number' ||
      typeof data.predicted_oil_pixels === 'number' ||
      typeof data.mean_oil_probability === 'number');

  if (!isStructuredPayload) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/oil-spill/detect"
      />
    );
  }

  const classes = Array.isArray(data.classes) ? data.classes : [];

  const metrics = [
    { label: 'Tile Count', value: formatInteger(data.tile_count), accent: 'text-ice-100' },
    { label: 'Valid Pixels', value: formatInteger(data.valid_pixels), accent: 'text-teal-300' },
    { label: 'NoData Pixels', value: formatInteger(data.nodata_pixels), accent: 'text-ice-300' },
    ...(typeof data.predicted_look_alike_pixels === 'number'
      ? [{ label: 'Look-Alike Pixels', value: formatInteger(data.predicted_look_alike_pixels), accent: 'text-cyan-200' }]
      : []),
    {
      label: 'Predicted Oil Pixels',
      value: formatInteger(data.predicted_oil_pixels),
      accent: 'text-cyan-300',
    },
    {
      label: 'Predicted Oil Percent',
      value: formatPercent(data.predicted_oil_percent),
      accent: 'text-cyan-300',
    },
    {
      label: 'Mean Oil Probability',
      value: formatProbability(data.mean_oil_probability),
      accent: 'text-amber-200',
    },
  ];

  return (
    <div className="space-y-4">
      {/* Prominent Backend Warning Banner */}
      {data.warning ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/12 px-3.5 py-3"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <div className="min-w-0">
            <div className="text-xs font-semibold text-amber-200">
              Scientific Verification Warning
            </div>
            <p className="mt-0.5 text-xs leading-relaxed text-amber-100/90">
              {data.warning}
            </p>
          </div>
        </div>
      ) : null}

      {/* Model & Classes */}
      <div className="flex flex-col gap-3 rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-3 sm:flex-row sm:items-center sm:justify-between">
        <div className="min-w-0">
          <div className="text-[11px] font-medium text-ice-400">Model</div>
          <div className="mt-0.5 text-sm font-semibold text-ice-100">
            {data.model || '—'}
          </div>
        </div>

        {classes.length > 0 ? (
          <div className="flex flex-wrap items-center gap-1.5">
            <span className="mr-1 text-[11px] text-ice-400">Classes:</span>
            {classes.map((cls) => (
              <Badge
                key={cls}
                variant={cls === 'mineral_oil' ? 'amber' : cls === 'look_alike' ? 'cyan' : 'neutral'}
                size="sm"
              >
                {cls}
              </Badge>
            ))}
          </div>
        ) : null}
      </div>

      {/* Exact Backend Metrics Grid */}
      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-3">
        {metrics.map((metric) => (
          <div
            key={metric.label}
            className="rounded-md border border-ocean-700 bg-ocean-900/80 px-3.5 py-2.5"
          >
            <div className="text-[11px] font-medium text-ice-400">{metric.label}</div>
            <div className={`mt-1 font-mono text-base font-semibold tabular-nums ${metric.accent}`}>
              {metric.value}
            </div>
          </div>
        ))}
      </div>

      {/* Optional Predicted Mask Preview & Geospatial Metadata */}
      {data.mask_image ? (
        <div className="overflow-hidden rounded-md border border-ocean-700 bg-ocean-950">
          <div className="flex flex-wrap items-center justify-between gap-2 border-b border-ocean-700/80 bg-ocean-900/80 px-3 py-1.5 text-[11px]">
            <span className="font-medium text-amber-200">Predicted Segmentation Mask Preview</span>
            <div className="flex items-center gap-3 text-[10px] text-ice-300">
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-sky-400" /> look_alike
              </span>
              <span className="inline-flex items-center gap-1">
                <span className="h-2.5 w-2.5 rounded-sm bg-amber-500" /> mineral_oil
              </span>
            </div>
          </div>
          <img
            src={data.mask_image}
            alt="Predicted oil spill segmentation mask"
            className="max-h-[360px] w-full object-contain p-2 bg-ocean-950"
          />
        </div>
      ) : (
        <div className="flex items-start gap-2 rounded-md border border-ocean-700 bg-ocean-900/60 px-3 py-2 text-[11px] text-ice-300">
          <Info className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
          <span>
            Aggregate GeoTIFF statistics only: this response did not include a segmentation mask preview.
          </span>
        </div>
      )}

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
              title="Raw JSON from POST /api/oil-spill/detect"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

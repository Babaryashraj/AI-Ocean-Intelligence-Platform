import { useState } from 'react';
import { AlertTriangle, ChevronDown, ChevronUp, Code2 } from 'lucide-react';
import { Badge } from '../ui/Badge.jsx';
import { ResponseViewer } from '../ui/ResponseViewer.jsx';

function formatProb(value) {
  if (typeof value !== 'number' || !Number.isFinite(value)) {
    return { pct: '—', raw: '—', widthPct: 0 };
  }
  const pct = value * 100;
  return {
    pct: `${pct.toFixed(2)}%`,
    raw: value.toFixed(5),
    widthPct: Math.max(0, Math.min(100, pct)),
  };
}

/**
 * Renders the FastAPI response from POST /api/v1/coral-bleaching/detect
 * (BioCLIP 2.5 ViT-H/14 ReefNet Bleaching LoRA — binary healthy vs bleached).
 */
export function CoralBleachingResults({ data, meta = null }) {
  const [showRaw, setShowRaw] = useState(false);

  const isStructured =
    data !== null &&
    typeof data === 'object' &&
    !Array.isArray(data) &&
    typeof data.prediction === 'string' &&
    data.probabilities &&
    typeof data.probabilities === 'object';

  if (!isStructured) {
    return (
      <ResponseViewer
        data={data}
        meta={meta}
        title="Actual Response from /api/v1/coral-bleaching/detect"
      />
    );
  }

  const healthy = formatProb(data.probabilities.healthy_hard_coral);
  const bleached = formatProb(data.probabilities.bleached_hard_coral);
  const isBleached = data.prediction.toLowerCase().includes('bleached');

  return (
    <div className="space-y-4">
      {data.warning ? (
        <div
          role="alert"
          className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/12 px-3.5 py-3"
        >
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
          <div className="min-w-0">
            <div className="text-xs font-semibold text-amber-200">Validation Warning</div>
            <p className="mt-0.5 text-xs leading-relaxed text-amber-100/90">{data.warning}</p>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5 sm:col-span-2">
          <div className="text-[11px] font-medium text-ice-400">Prediction</div>
          <div className="mt-1.5 flex flex-wrap items-center gap-2">
            <Badge variant={isBleached ? 'amber' : 'teal'} size="md">
              {data.prediction}
            </Badge>
            <span className="font-mono text-xs text-ice-200 tabular-nums">
              {formatProb(data.confidence).pct} confidence
            </span>
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Strict Tensors Loaded</div>
          <div className="mt-1.5 font-mono text-base font-semibold text-teal-300 tabular-nums">
            {data.strict_tensors_loaded ?? '—'}
          </div>
        </div>

        <div className="rounded-md border border-ocean-700 bg-ocean-900/90 px-3.5 py-2.5">
          <div className="text-[11px] font-medium text-ice-400">Inference Time</div>
          <div className="mt-1.5 font-mono text-base font-semibold text-ice-100 tabular-nums">
            {typeof data.inference_time_ms === 'number' ? `${data.inference_time_ms.toFixed(1)} ms` : '—'}
          </div>
        </div>
      </div>

      <div className="space-y-3 rounded-md border border-ocean-700 bg-ocean-900/80 p-3.5">
        <div className="text-[11px] font-semibold tracking-wider text-ice-300 uppercase">
          Class Probabilities ({data.model || 'BioCLIP LoRA'})
        </div>

        <div className="space-y-2.5">
          <div className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-teal-300">healthy hard coral</span>
              <span className="font-mono tabular-nums">
                <span className="font-semibold text-teal-300">{healthy.pct}</span>
                <span className="ml-2 text-[11px] text-ice-400">({healthy.raw})</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-ocean-950">
              <div className="h-full bg-teal-400" style={{ width: `${healthy.widthPct}%` }} />
            </div>
          </div>

          <div className="space-y-1">
            <div className="flex items-center justify-between gap-2 text-xs">
              <span className="font-medium text-amber-200">bleached hard coral</span>
              <span className="font-mono tabular-nums">
                <span className="font-semibold text-amber-200">{bleached.pct}</span>
                <span className="ml-2 text-[11px] text-ice-400">({bleached.raw})</span>
              </span>
            </div>
            <div className="h-2 w-full overflow-hidden rounded-full bg-ocean-950">
              <div className="h-full bg-amber-400" style={{ width: `${bleached.widthPct}%` }} />
            </div>
          </div>
        </div>
      </div>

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
              title="Raw JSON from POST /api/v1/coral-bleaching/detect"
            />
          </div>
        ) : null}
      </div>
    </div>
  );
}

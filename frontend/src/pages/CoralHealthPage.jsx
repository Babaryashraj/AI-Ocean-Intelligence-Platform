import { AlertTriangle, RefreshCw, ShieldQuestion } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { coralHealthService } from '../services/index.js';
import { useAsyncState, usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  ErrorState,
  PageHeader,
  ResponseViewer,
  StatCard,
} from '../components/ui/index.js';

export default function CoralHealthPage() {
  const meta = getModuleById('coral-health');
  usePageMeta(meta.name);

  const statusState = useAsyncState(() => coralHealthService.getHealth(), { immediate: false });

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description={meta.description}
        statusBadge={<Badge variant="amber">Model Unavailable</Badge>}
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={() => statusState.execute()}
            disabled={statusState.isLoading}
          >
            {statusState.isLoading ? 'Checking…' : 'Check Backend Status'}
          </Button>
        }
      />

      <div
        role="alert"
        className="flex items-start gap-2.5 rounded-md border border-amber-500/45 bg-amber-500/10 px-4 py-3 text-xs leading-relaxed text-amber-100"
      >
        <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-300" aria-hidden="true" />
        <div>
          <div className="font-semibold text-amber-200">
            Standalone Multi-Class Coral Disease Model Not Available
          </div>
          <p className="mt-1">
            Module 9 is intentionally distinct from <strong>Coral Reef Segmentation (Module 4)</strong> and{' '}
            <strong>Coral Bleaching Detection (Module 5, binary healthy vs bleached)</strong>. Queries against the
            Hugging Face Hub for <em>coral disease</em>, <em>coral-disease</em>, <em>sctld</em>, and{' '}
            <em>coral condition</em> returned zero open pretrained image-classification checkpoints, and binary
            bleaching models (e.g., <code className="font-mono">prithivMLmods/Coral-Health</code>) were not duplicated
            here. No disease predictions are fabricated.
          </p>
        </div>
      </div>

      <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
        <StatCard
          label="Module Status"
          value={statusState.data ? statusState.data.status : 'Unavailable'}
          sublabel="Honest readiness state"
          icon={ShieldQuestion}
          accent="amber"
        />
        <StatCard
          label="Target Scope"
          value="Disease"
          sublabel="Black/White Band, SCTLD, Healthy"
          icon={ShieldQuestion}
          accent="cyan"
        />
        <StatCard
          label="Module 4 Reuse"
          value="Rejected"
          sublabel="Segmentation != disease diagnosis"
          icon={AlertTriangle}
          accent="slate"
        />
        <StatCard
          label="Module 5 Reuse"
          value="Rejected"
          sublabel="Binary bleaching kept separate"
          icon={AlertTriangle}
          accent="slate"
        />
      </div>

      <Card className="space-y-3">
        <CardHeader
          title="Proposed Path Forward (Requires Approval & Dataset)"
          subtitle="No model has been trained or substituted without approval"
          icon={ShieldQuestion}
        />
        <ul className="list-disc space-y-1.5 pl-5 text-xs leading-relaxed text-ice-200">
          <li>Acquire a curated, multi-class underwater coral pathology dataset with expert-verified labels (e.g., healthy, black band, white band, yellow band, stony coral tissue loss disease).</li>
          <li>Apply transfer learning on top of a reef-domain backbone (such as frozen <code className="font-mono text-cyan-300">imageomics/bioclip-2.5-vith14</code> or <code className="font-mono text-cyan-300">dinov2-base</code>) with strict hold-out validation by reef site to avoid geographic leakage.</li>
          <li>Document class precision/recall, regional domain-shift caveats (Caribbean vs Indo-Pacific syndromes), and license before enabling <code className="font-mono text-cyan-300">POST /api/v1/coral-health/detect</code>.</li>
        </ul>
      </Card>

      {statusState.isError ? (
        <ErrorState
          title="Could not reach Module 9 status endpoint"
          message={statusState.error?.message}
          status={statusState.error?.status}
          onRetry={() => statusState.execute()}
          compact
        />
      ) : statusState.data ? (
        <ResponseViewer
          data={statusState.data}
          title="Backend Status (GET /api/v1/coral-health/health)"
        />
      ) : null}
    </div>
  );
}

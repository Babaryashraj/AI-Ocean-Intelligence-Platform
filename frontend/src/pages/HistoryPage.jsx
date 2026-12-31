import { useState } from 'react';
import { History, RefreshCw } from 'lucide-react';
import { getModuleById } from '../config/modules.js';
import { historyService } from '../services/index.js';
import { useAsyncState, usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  DataTable,
  EmptyState,
  ErrorState,
  Input,
  LoadingState,
  PageHeader,
} from '../components/ui/index.js';

const COLUMNS = [
  { key: 'event_id', label: 'Event ID', mono: true },
  { key: 'vessel_name', label: 'Vessel' },
  { key: 'mmsi', label: 'MMSI', mono: true },
  { key: 'screening_status', label: 'Screening Status' },
  { key: 'indicators', label: 'Indicators' },
  { key: 'saved_at', label: 'Saved At (UTC)', mono: true },
];

export default function HistoryPage() {
  const meta = getModuleById('history');
  usePageMeta(meta.name);

  const [page, setPage] = useState(1);
  const [pageSize, setPageSize] = useState(20);

  const historyState = useAsyncState(
    () => historyService.listRecords({ page: Number(page) || 1, page_size: Number(pageSize) || 20 }),
    { immediate: false }
  );

  const records = Array.isArray(historyState.data?.records) ? historyState.data.records : [];
  const rows = records.map((r, idx) => ({
    id: r.event_id || idx,
    event_id: r.event_id ? r.event_id.slice(0, 12) : '—',
    vessel_name: r.vessel?.name || '—',
    mmsi: r.vessel?.mmsi || '—',
    screening_status: r.screening_status || '—',
    indicators: Array.isArray(r.indicators) ? r.indicators.join(', ') : '—',
    saved_at: r.saved_at ? String(r.saved_at).slice(0, 19).replace('T', ' ') : '—',
  }));

  return (
    <div className="space-y-6">
      <PageHeader
        category={meta.category}
        title={meta.name}
        description="MongoDB-backed paginated ledger for illegal-fishing risk screening assessments (GET /api/v1/illegal-fishing/history)."
        statusBadge={<Badge variant="cyan">MongoDB Route Wired</Badge>}
        actions={
          <Button
            variant="primary"
            size="sm"
            icon={RefreshCw}
            onClick={() => historyState.execute()}
            disabled={historyState.isLoading}
          >
            {historyState.isLoading ? 'Querying…' : 'Query MongoDB History'}
          </Button>
        }
      />

      <Card className="space-y-4">
        <CardHeader
          title="Pagination Controls"
          subtitle="Requires MONGODB_URI configured in ai_service/.env"
          icon={History}
        />
        <div className="grid grid-cols-1 gap-3 sm:grid-cols-2 lg:grid-cols-4">
          <Input
            id="history-page"
            label="Page"
            type="number"
            value={page}
            onChange={(e) => setPage(e.target.value)}
          />
          <Input
            id="history-page-size"
            label="Page Size"
            type="number"
            value={pageSize}
            onChange={(e) => setPageSize(e.target.value)}
          />
        </div>
      </Card>

      <Card className="space-y-4">
        <CardHeader
          title="Assessment Ledger"
          subtitle={
            historyState.data
              ? `Page ${historyState.data.page} of ${historyState.data.total_pages || 1} (${historyState.data.total_documents} total records)`
              : 'No fabricated historical records are shown'
          }
          icon={History}
          action={<Badge variant="neutral">{rows.length} rows</Badge>}
        />

        {historyState.isLoading ? (
          <LoadingState compact title="Querying MongoDB history" />
        ) : historyState.isError ? (
          <ErrorState
            title="MongoDB history query failed"
            message={historyState.error?.message}
            status={historyState.error?.status}
            onRetry={() => historyState.execute()}
            compact
          />
        ) : (
          <DataTable
            columns={COLUMNS}
            rows={rows}
            emptyContent={
              <EmptyState
                icon={History}
                title="No history records loaded"
                description="Click 'Query MongoDB History' once MONGODB_URI is configured on the FastAPI server."
                compact
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

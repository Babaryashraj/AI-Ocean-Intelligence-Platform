import { useEffect, useState } from 'react';
import { Link } from 'react-router-dom';
import { Database, ImageIcon, Play, RefreshCw, Settings, Trash2, UploadCloud } from 'lucide-react';
import { env } from '../../config/env.js';
import { useAsyncState, usePageMeta } from '../../hooks/index.js';
import {
  AsyncBoundary,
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
  PendingEndpointBanner,
  ResponseViewer,
  StatCard,
} from '../../components/ui/index.js';
import { ActivitySeriesChart } from '../../components/charts/ActivitySeriesChart.jsx';

/**
 * Reusable scientific monitoring module template.
 *
 * When a service has a verified `endpoints.analyze` path configured (imagery mode),
 * submitting sends ONLY the actual selected `File` object via `service.uploadAnalysis()`
 * using multipart/form-data field `service.fileFieldName` (default `'file'`).
 * Unverified `summary`, `list`, and `detail` endpoints remain pending configuration.
 */
export function MonitoringModulePage({
  moduleMeta,
  service,
  icon: Icon,
  kpis = [],
  columns = [],
  inputMode = 'imagery', // 'imagery' | 'tabular' | 'telemetry'
  inputTitle = 'Analysis Input',
  inputDescription = 'Prepare imagery or parameters for backend FastAPI inference.',
  acceptedFiles = 'image/png,image/jpeg,image/tiff,.tif,.tiff',
  uploadPrompt = 'Choose satellite, aerial, or survey file',
  uploadHint = null,
  inputNotice = null,
  validateFile = null,
  parameterFields = [],
  showSeriesChart = true,
  emptyTableTitle = 'No backend records available',
  emptyTableDescription = 'Connect the verified FastAPI list endpoint to populate real observations.',
  outputSubtitle = 'Displays the verbatim response returned by FastAPI without assuming undocumented fields',
  renderResult = null,
}) {
  usePageMeta(moduleMeta?.name || 'Monitoring Module');

  const analyzeEndpoint = service?.endpoints?.analyze || null;
  const fileFieldName = service?.fileFieldName || 'file';
  const isAnalyzeConfigured = Boolean(analyzeEndpoint);

  const [selectedFile, setSelectedFile] = useState(null);
  const [previewUrl, setPreviewUrl] = useState(null);
  const [uploadProgress, setUploadProgress] = useState(null);
  const [params, setParams] = useState(() =>
    parameterFields.reduce((acc, field) => {
      acc[field.name] = field.defaultValue ?? '';
      return acc;
    }, {})
  );
  const [submissionNote, setSubmissionNote] = useState(null);

  useEffect(() => {
    if (!selectedFile || !selectedFile.type?.startsWith('image/')) {
      setPreviewUrl(null);
      return undefined;
    }

    // Some browsers (e.g., Chrome) cannot natively decode GeoTIFF/TIFF in <img>
    if (/image\/tiff/i.test(selectedFile.type)) {
      setPreviewUrl(null);
      return undefined;
    }

    const url = URL.createObjectURL(selectedFile);
    setPreviewUrl(url);
    return () => {
      URL.revokeObjectURL(url);
    };
  }, [selectedFile]);

  const listState = useAsyncState(() => service.listRecords(params), {
    immediate: false,
  });

  const analyzeState = useAsyncState(
    (payload) => {
      if (inputMode === 'imagery') {
        return service.uploadAnalysis({
          file: payload.file,
          fields: {},
          fieldName: fileFieldName,
          onUploadProgress: (progressEvent) => {
            if (progressEvent?.total) {
              setUploadProgress(
                Math.min(100, Math.round((progressEvent.loaded * 100) / progressEvent.total))
              );
            }
          },
        });
      }
      return service.submitAnalysis(payload);
    },
    { immediate: false }
  );

  const handleFileChange = (e) => {
    const file = e.target.files?.[0] || null;
    setSubmissionNote(null);
    setUploadProgress(null);
    analyzeState.reset();
    e.target.value = '';

    if (file && typeof validateFile === 'function') {
      const validationError = validateFile(file);
      if (validationError) {
        setSelectedFile(null);
        setSubmissionNote(validationError);
        return;
      }
    }

    setSelectedFile(file);
  };

  const handleClearFile = () => {
    setSelectedFile(null);
    setSubmissionNote(null);
    setUploadProgress(null);
    analyzeState.reset();
  };

  const executeAnalysis = async () => {
    setSubmissionNote(null);
    setUploadProgress(inputMode === 'imagery' ? 0 : null);

    if (inputMode === 'imagery') {
      if (!selectedFile) {
        setUploadProgress(null);
        setSubmissionNote('Select a local imagery file first to submit an analysis request.');
        return;
      }
      await analyzeState.execute({ file: selectedFile });
    } else {
      await analyzeState.execute({ ...params });
    }

    setUploadProgress(null);
  };

  const handleSubmit = async (e) => {
    e.preventDefault();
    await executeAnalysis();
  };

  const headerBadge = isAnalyzeConfigured ? (
    <Badge variant={env.isApiBaseConfigured ? 'cyan' : 'amber'}>
      {env.isApiBaseConfigured
        ? 'POST Route Configured (Unverified Live)'
        : 'Set VITE_API_BASE_URL'}
    </Badge>
  ) : (
    <Badge variant="amber">API Pending Configuration</Badge>
  );

  return (
    <div className="space-y-6">
      <PageHeader
        category={moduleMeta?.category}
        title={moduleMeta?.name}
        description={moduleMeta?.description}
        statusBadge={headerBadge}
        actions={
          <Button
            variant="secondary"
            size="sm"
            icon={RefreshCw}
            onClick={() => listState.execute()}
            disabled={listState.isLoading}
          >
            {listState.isLoading ? 'Loading…' : 'Fetch Records'}
          </Button>
        }
      />

      {isAnalyzeConfigured ? (
        <div className="flex flex-col gap-3 rounded-lg border border-cyan-500/30 bg-cyan-500/6 px-4 py-3.5 sm:flex-row sm:items-center sm:justify-between">
          <div className="min-w-0">
            <div className="flex flex-wrap items-center gap-2">
              <span className="text-xs font-semibold text-cyan-300">
                Inference Endpoint Configured
              </span>
              <code className="rounded bg-ocean-900 px-1.5 py-0.5 font-mono text-[11px] text-ice-100">
                POST {analyzeEndpoint}
              </code>
              <Badge variant="neutral" size="sm">
                multipart field: {fileFieldName}
              </Badge>
            </div>
            <p className="mt-1 text-xs leading-relaxed text-ice-300">
              {env.isApiBaseConfigured
                ? `Configured base URL: ${env.apiBaseUrl}. `
                : 'VITE_API_BASE_URL is not set yet in .env — upload requests require it. '}
              Live integration is unverified until a request succeeds against the running FastAPI backend. Summary, list, and detail endpoints remain pending configuration.
            </p>
          </div>
          <Link
            to="/settings"
            className="inline-flex shrink-0 items-center gap-1.5 self-start rounded-md border border-ocean-600 bg-ocean-900 px-2.5 py-1.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/40 hover:text-cyan-300 sm:self-center"
          >
            <Settings className="h-3.5 w-3.5" aria-hidden="true" />
            API Settings
          </Link>
        </div>
      ) : (
        <PendingEndpointBanner
          moduleName={moduleMeta?.name}
          serviceKey={moduleMeta?.serviceKey}
          note={moduleMeta?.endpointNote}
        />
      )}

      {/* Metric Slots (strictly blank/unpopulated until summary API is confirmed) */}
      {kpis.length > 0 ? (
        <div className="grid grid-cols-1 gap-3.5 sm:grid-cols-2 lg:grid-cols-4">
          {kpis.map((kpi) => (
            <StatCard
              key={kpi.label}
              label={kpi.label}
              value="—"
              unit={kpi.unit}
              sublabel={kpi.sublabel}
              icon={kpi.icon || Icon}
              accent={kpi.accent || 'cyan'}
              status="pending-config"
            />
          ))}
        </div>
      ) : null}

      {/* Input Panel + Actual Backend Response Panel */}
      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        <Card className="space-y-4 xl:col-span-5">
          <CardHeader
            title={inputTitle}
            subtitle={inputDescription}
            icon={inputMode === 'imagery' ? UploadCloud : Icon}
          />

          <form onSubmit={handleSubmit} className="space-y-4">
            {inputNotice ? (
              <div className="rounded-md border border-cyan-500/30 bg-cyan-500/6 px-3 py-2 text-[11px] leading-relaxed text-ice-200">
                {inputNotice}
              </div>
            ) : null}

            {inputMode === 'imagery' ? (
              <div className="space-y-3">
                <label className="flex cursor-pointer flex-col items-center justify-center rounded-md border border-dashed border-ocean-600 bg-ocean-900/70 px-4 py-6 text-center transition-colors hover:border-cyan-500/50 hover:bg-ocean-900">
                  <UploadCloud className="h-6 w-6 text-cyan-400" aria-hidden="true" />
                  <span className="mt-2 text-xs font-medium text-ice-100">
                    {selectedFile ? selectedFile.name : uploadPrompt}
                  </span>
                  <span className="mt-1 text-[11px] text-ice-400">
                    {selectedFile
                      ? `${selectedFile.type || 'unknown MIME'} · ${(selectedFile.size / 1024).toFixed(1)} KB`
                      : uploadHint || `PNG, JPEG, or GeoTIFF · sent as multipart field "${fileFieldName}"`}
                  </span>
                  <input
                    type="file"
                    accept={acceptedFiles}
                    onChange={handleFileChange}
                    className="sr-only"
                  />
                </label>

                {selectedFile ? (
                  <div className="overflow-hidden rounded-md border border-ocean-700 bg-ocean-950">
                    <div className="flex items-center justify-between border-b border-ocean-700/80 bg-ocean-900/80 px-3 py-1.5">
                      <span className="inline-flex items-center gap-1.5 text-[11px] font-medium text-ice-200">
                        <ImageIcon className="h-3.5 w-3.5 text-cyan-400" aria-hidden="true" />
                        Selected Image Preview
                      </span>
                      <button
                        type="button"
                        onClick={handleClearFile}
                        className="inline-flex items-center gap-1 text-[11px] text-ice-400 transition-colors hover:text-red-300"
                      >
                        <Trash2 className="h-3 w-3" aria-hidden="true" />
                        Clear
                      </button>
                    </div>
                    {previewUrl ? (
                      <img
                        src={previewUrl}
                        alt={`Selected input: ${selectedFile.name}`}
                        className="max-h-[240px] w-full object-contain bg-ocean-950 p-2"
                      />
                    ) : (
                      <div className="px-3 py-5 text-center text-[11px] text-ice-400">
                        Browser preview unavailable for this file format ({selectedFile.type || selectedFile.name}), but the actual File object will be uploaded via FormData.
                      </div>
                    )}
                  </div>
                ) : null}

                {uploadProgress !== null && analyzeState.isLoading ? (
                  <div className="space-y-1">
                    <div className="flex justify-between font-mono text-[10px] text-ice-300">
                      <span>Uploading {fileFieldName}…</span>
                      <span>{uploadProgress}%</span>
                    </div>
                    <div className="h-1.5 w-full overflow-hidden rounded-full bg-ocean-900">
                      <div
                        className="h-full bg-cyan-400 transition-[width] duration-150"
                        style={{ width: `${uploadProgress}%` }}
                      />
                    </div>
                  </div>
                ) : null}
              </div>
            ) : null}

            {parameterFields.length > 0 ? (
              <div className="space-y-2">
                <div className="grid grid-cols-1 gap-3 sm:grid-cols-2">
                  {parameterFields.map((field) => (
                    <Input
                      key={field.name}
                      id={`${moduleMeta?.id}-${field.name}`}
                      label={field.label}
                      type={field.type || 'text'}
                      placeholder={field.placeholder}
                      value={params[field.name] ?? ''}
                      onChange={(e) =>
                        setParams((prev) => ({ ...prev, [field.name]: e.target.value }))
                      }
                      hint={field.hint}
                    />
                  ))}
                </div>
                {inputMode === 'imagery' && isAnalyzeConfigured ? (
                  <p className="text-[11px] text-ice-400">
                    Only the required <code className="font-mono text-cyan-300">{fileFieldName}</code> field is sent to <code className="font-mono text-ice-300">{analyzeEndpoint}</code>; filter fields apply to list queries once configured.
                  </p>
                ) : null}
              </div>
            ) : null}

            {submissionNote ? (
              <p
                role="alert"
                className="rounded-md border border-amber-500/35 bg-amber-500/8 px-3 py-2 text-xs leading-relaxed text-amber-100"
              >
                {submissionNote}
              </p>
            ) : null}

            <div className="flex flex-wrap items-center justify-between gap-2 pt-1">
              <span className="truncate font-mono text-[10px] text-ice-400">
                {isAnalyzeConfigured
                  ? `POST ${analyzeEndpoint}`
                  : `Target: ${service?.moduleName}`}
              </span>
              <Button
                type="submit"
                variant="primary"
                size="sm"
                icon={Play}
                disabled={analyzeState.isLoading}
              >
                {analyzeState.isLoading
                  ? 'Submitting…'
                  : inputMode === 'imagery'
                    ? 'Run Analysis'
                    : 'Run Screening'}
              </Button>
            </div>
          </form>
        </Card>

        <Card className="flex flex-col gap-4 xl:col-span-7">
          <CardHeader
            title="Analysis Output & Backend Response"
            subtitle={outputSubtitle}
            icon={Database}
            action={
              <Badge
                variant={
                  analyzeState.isError
                    ? 'red'
                    : analyzeState.isSuccess
                      ? 'teal'
                      : analyzeState.isLoading
                        ? 'cyan'
                        : 'amber'
                }
              >
                {analyzeState.isLoading
                  ? 'Requesting'
                  : analyzeState.isSuccess
                    ? 'Response Received'
                    : analyzeState.isEmpty
                      ? 'Empty Response'
                      : analyzeState.isPendingConfig
                        ? 'Config Required'
                        : analyzeState.isError
                          ? 'Request Failed'
                          : 'Awaiting Run'}
              </Badge>
            }
          />

          <div className="flex flex-1 flex-col justify-center">
            {analyzeState.isIdle ? (
              <EmptyState
                icon={Icon}
                title="No prediction output generated"
                description="Select an image and submit it to inspect the actual FastAPI response. No confidence scores, detections, or metrics are fabricated."
              />
            ) : (
              <AsyncBoundary
                state={analyzeState}
                onRetry={executeAnalysis}
                loadingTitle="Uploading to FastAPI"
                loadingDescription={
                  analyzeEndpoint
                    ? `Sending multipart/form-data request to POST ${analyzeEndpoint}.`
                    : 'Waiting for backend inference response.'
                }
                pendingTitle={
                  env.isApiBaseConfigured
                    ? 'Endpoint not yet configured'
                    : 'VITE_API_BASE_URL not configured'
                }
                emptyTitle="Backend returned an empty response"
                emptyDescription="The endpoint responded with no payload content."
                errorTitle="Analysis request failed"
              >
                {(data, meta) =>
                  typeof renderResult === 'function' ? (
                    renderResult(data, meta)
                  ) : (
                    <ResponseViewer
                      data={data}
                      meta={meta}
                      title={`Actual Response from ${analyzeEndpoint || service?.moduleName}`}
                    />
                  )
                }
              </AsyncBoundary>
            )}
          </div>
        </Card>
      </div>

      {showSeriesChart ? (
        <ActivitySeriesChart
          title={`${moduleMeta?.shortName || moduleMeta?.name} Trend`}
          subtitle="Time-series chart container awaiting FastAPI historical telemetry"
        />
      ) : null}

      {/* Structured Records Table (list endpoints remain pending configuration) */}
      <Card className="space-y-4">
        <CardHeader
          title="Recent Records & Assessments"
          subtitle="Schema ready for MongoDB-backed documents returned by FastAPI"
          icon={Database}
        />

        {listState.isLoading ? (
          <LoadingState compact />
        ) : listState.isError ? (
          <ErrorState
            title="Could not load records"
            message={listState.error?.message}
            code={listState.error?.code}
            status={listState.error?.status}
            onRetry={() => listState.execute()}
            compact
          />
        ) : (
          <DataTable
            columns={columns}
            rows={[]}
            emptyContent={
              <EmptyState
                icon={Icon}
                title={
                  listState.isPendingConfig
                    ? 'List endpoint pending configuration'
                    : emptyTableTitle
                }
                description={
                  listState.isPendingConfig
                    ? listState.error?.message
                    : emptyTableDescription
                }
                compact
              />
            }
          />
        )}
      </Card>
    </div>
  );
}

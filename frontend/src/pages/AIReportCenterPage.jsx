import { useEffect, useState } from 'react';
import { Link, useSearchParams } from 'react-router-dom';
import {
  ArrowRight,
  Check,
  Download,
  FileText,
  History,
  List,
  RefreshCw,
  Save,
  ShieldAlert,
} from 'lucide-react';
import { usePageMeta } from '../hooks/index.js';
import { PageHeader } from '../components/ui/PageHeader.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { intelligenceService } from '../services/intelligenceService.js';

function listToLines(value) {
  return Array.isArray(value) ? value.join('\n') : typeof value === 'string' ? value : '';
}

function linesToList(text) {
  return text
    .split('\n')
    .map((line) => line.trim())
    .filter(Boolean);
}

function renderSectionValue(value) {
  if (value === null || value === undefined) {
    return <p className="text-xs italic text-amber-200">Not provided / missing — human verification required.</p>;
  }
  if (typeof value === 'string') {
    return <p className="whitespace-pre-wrap text-xs leading-relaxed text-ice-200">{value}</p>;
  }
  if (Array.isArray(value)) {
    if (!value.length) return <p className="text-xs italic text-ice-400">No entries supplied.</p>;
    if (value.every((v) => typeof v === 'string' || typeof v === 'number' || typeof v === 'boolean')) {
      return (
        <ul className="list-disc space-y-1 pl-4 text-xs text-ice-200">
          {value.map((entry, idx) => (
            <li key={idx}>{String(entry)}</li>
          ))}
        </ul>
      );
    }
    return (
      <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded bg-ocean-950 p-2 font-mono text-[10px] text-ice-200">
        {JSON.stringify(value, null, 2)}
      </pre>
    );
  }
  return (
    <pre className="max-h-60 overflow-auto whitespace-pre-wrap break-words rounded bg-ocean-950 p-2 font-mono text-[10px] text-ice-200">
      {JSON.stringify(value, null, 2)}
    </pre>
  );
}

export default function AIReportCenterPage() {
  usePageMeta('AI Report Center');
  const [searchParams, setSearchParams] = useSearchParams();

  const [reportId, setReportId] = useState(() => searchParams.get('reportId') || '');
  const [token, setToken] = useState('');
  const [reportsList, setReportsList] = useState([]);
  const [report, setReport] = useState(null);
  const [versions, setVersions] = useState([]);

  const [summary, setSummary] = useState('');
  const [classification, setClassification] = useState('');
  const [envSignificance, setEnvSignificance] = useState('');
  const [uncertainty, setUncertainty] = useState('');
  const [inspection, setInspection] = useState('');
  const [correctiveActions, setCorrectiveActions] = useState('');
  const [changeNote, setChangeNote] = useState('Human review edit');
  const [approvalNote, setApprovalNote] = useState('Reviewed against source evidence.');
  const [showRawJson, setShowRawJson] = useState(false);

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  useEffect(() => {
    const queryId = searchParams.get('reportId');
    if (queryId && queryId !== reportId) {
      setReportId(queryId);
    }
  }, [searchParams]);

  const hydrateEditFields = (doc) => {
    const r = doc?.report || {};
    setSummary(r.executive_summary || '');
    setClassification(r.incident_classification || '');
    setEnvSignificance(listToLines(r.environmental_significance));
    setUncertainty(listToLines(r.confidence_and_uncertainty));
    setInspection(listToLines(r.recommended_inspection));
    setCorrectiveActions(listToLines(r.recommended_corrective_actions));
  };

  const loadReportsList = async () => {
    if (!token.trim()) {
      setError('Enter the backend action token first to list protected reports.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const data = await intelligenceService.listReports(token);
      setReportsList(data.reports || []);
      if ((data.reports || []).length > 0 && !reportId.trim()) {
        setReportId(data.reports[0].id);
      }
      setNotice(`Loaded ${(data.reports || []).length} report(s) from ${data.storage_backend}.`);
    } catch (err) {
      setError(err.message || 'Could not load report list.');
    } finally {
      setBusy(false);
    }
  };

  const loadReport = async (overrideId) => {
    const targetId = (typeof overrideId === 'string' ? overrideId : reportId).trim();
    if (!targetId || !token.trim()) {
      setError('Provide both a valid Report ID and the backend action token.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const [result, versionData] = await Promise.all([
        intelligenceService.getReport(targetId, token),
        intelligenceService.getReportVersions(targetId, token).catch(() => ({ versions: [] })),
      ]);
      setReport(result);
      setVersions(versionData.versions || []);
      hydrateEditFields(result);
      setSearchParams({ reportId: targetId }, { replace: true });
      setNotice(`Loaded report ${result.id} (version ${result.version}, state: ${result.state}).`);
    } catch (err) {
      setError(err.message || 'Could not load report.');
    } finally {
      setBusy(false);
    }
  };

  const saveEdits = async () => {
    if (!report) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updates = {
        executive_summary: summary,
        incident_classification: classification,
        environmental_significance: linesToList(envSignificance),
        confidence_and_uncertainty: linesToList(uncertainty),
        recommended_inspection: linesToList(inspection),
        recommended_corrective_actions: linesToList(correctiveActions),
      };
      const result = await intelligenceService.editReport(
        report.id,
        updates,
        token,
        changeNote.trim() || 'Human review edit'
      );
      setReport(result);
      hydrateEditFields(result);
      const versionData = await intelligenceService
        .getReportVersions(report.id, token)
        .catch(() => ({ versions: [] }));
      setVersions(versionData.versions || []);
      setNotice(
        `Saved version ${result.version}. Edits reset report state to "review" and clear prior approval.`
      );
    } catch (err) {
      setError(err.message || 'Could not save report edits.');
    } finally {
      setBusy(false);
    }
  };

  const approve = async () => {
    if (!report) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await intelligenceService.approve(report.id, approvalNote.trim(), token);
      setReport(result);
      setNotice('Human approval recorded in backend audit log. No government submission was made.');
    } catch (err) {
      setError(err.message || 'Could not approve report.');
    } finally {
      setBusy(false);
    }
  };

  const download = async () => {
    if (!report) return;
    setBusy(true);
    setError('');
    try {
      const blob = await intelligenceService.downloadPdf(report.id, token);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `environmental-report-${report.id}.pdf`;
      document.body.appendChild(anchor);
      anchor.click();
      anchor.remove();
      URL.revokeObjectURL(url);
      setNotice(`PDF downloaded for report ${report.id} (version ${report.version}).`);
    } catch (err) {
      setError(err.message || 'Could not generate or download PDF.');
    } finally {
      setBusy(false);
    }
  };

  const r = report?.report || {};
  const sections = report
    ? [
        ['1. Report Identification', r.identification],
        ['2. Executive Summary', r.executive_summary],
        ['3. Incident Classification', r.incident_classification],
        ['4. Geographic Information', r.geographic_information],
        ['5. Observation Details', r.observation_details],
        ['6. AI Model Findings', r.ai_model_findings],
        ['7. Supporting Evidence IDs', r.supporting_evidence],
        ['8. Environmental Significance', r.environmental_significance],
        ['9. Confidence and Uncertainty', r.confidence_and_uncertainty],
        ['10. Recommended Inspection', r.recommended_inspection],
        ['11. Recommended Corrective Actions', r.recommended_corrective_actions],
        ['12. Suggested Responsible Authority', r.suggested_responsible_authority],
        ['13. Limitations and Verification Requirements', r.limitations_and_verification],
        ['14. Evidence Appendix', r.evidence_appendix],
      ]
    : [];

  return (
    <div className="space-y-5">
      <PageHeader
        category="AI Report Center"
        title="AI Report Center"
        description="Retrieve real MongoDB Atlas reports, inspect all 14 structured sections and evidence appendix, save versioned edits, download the PDF, and record protected human approval."
      />

      {error && (
        <div role="alert" className="flex items-start gap-2 rounded border border-red-500/40 bg-red-500/10 p-3 text-sm text-red-100">
          <ShieldAlert className="mt-0.5 h-4 w-4 shrink-0 text-red-300" />
          <span>{error}</span>
        </div>
      )}
      {notice && (
        <div role="status" className="rounded border border-teal-500/30 bg-teal-500/10 p-3 text-sm text-teal-100">
          {notice}
        </div>
      )}

      <Card>
        <CardHeader
          icon={FileText}
          title="Select or open a report"
          subtitle="Action token stays in React state only — never saved to localStorage or a database."
        />
        <div className="mt-3 grid gap-3 md:grid-cols-[1fr_1fr_auto_auto]">
          <label className="text-xs text-ice-300">
            Backend action token
            <input
              type="password"
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="INTELLIGENCE_API_TOKEN"
              className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
            />
          </label>
          <div className="text-xs text-ice-300">
            Report selection
            {reportsList.length > 0 ? (
              <select
                value={reportId}
                onChange={(e) => setReportId(e.target.value)}
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
              >
                <option value="">-- Choose a saved report --</option>
                {reportsList.map((item) => (
                  <option key={item.id} value={item.id}>
                    {item.incident_title} · v{item.version} · {item.state} · {item.id.slice(0, 8)}
                  </option>
                ))}
              </select>
            ) : reportId ? (
              <div className="mt-1 rounded border border-ocean-700 bg-ocean-950 px-3 py-2 font-mono text-[11px] text-ice-200">
                ID from the incident workflow: {reportId}
              </div>
            ) : (
              <div className="mt-1 rounded border border-ocean-700 bg-ocean-950 px-3 py-2 text-[11px] text-ice-400">
                Load saved reports to select a real report ID.
              </div>
            )}
          </div>
          <Button
            className="self-end"
            variant="outline"
            icon={List}
            onClick={loadReportsList}
            disabled={busy || !token.trim()}
          >
            List reports
          </Button>
          <Button
            className="self-end"
            icon={RefreshCw}
            onClick={() => loadReport()}
            disabled={busy || !reportId.trim() || !token.trim()}
          >
            {busy ? 'Working…' : 'Load report'}
          </Button>
        </div>

      </Card>

      {report && (
        <>
          <Card>
            <div className="flex flex-wrap items-center justify-between gap-3">
              <CardHeader
                title={r.incident_title || 'Environmental incident report'}
                subtitle={`Report ${report.id} · Incident ${report.incident_id} · Version ${report.version} · ${r.provider?.model || 'Gemini'}`}
              />
              <div className="flex flex-wrap items-center gap-2">
                <Badge
                  variant={
                    report.state === 'approved'
                      ? 'teal'
                      : report.state === 'submitted'
                        ? 'cyan'
                        : 'amber'
                  }
                >
                  {report.state}
                </Badge>
                {report.state === 'approved' && (
                  <Link
                    to={`/government-submissions?reportId=${encodeURIComponent(report.id)}`}
                    className="inline-flex items-center gap-1 rounded border border-cyan-500/40 bg-cyan-500/10 px-2.5 py-1 text-xs font-medium text-cyan-200 hover:bg-cyan-500/20"
                  >
                    Prepare gov submission <ArrowRight className="h-3 w-3" />
                  </Link>
                )}
              </div>
            </div>

            <div className="mt-4 grid gap-3 md:grid-cols-2">
              <label className="text-xs text-ice-300">
                Executive summary
                <textarea
                  rows={4}
                  value={summary}
                  onChange={(e) => setSummary(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Incident classification
                <textarea
                  rows={4}
                  value={classification}
                  onChange={(e) => setClassification(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Environmental significance (one item per line)
                <textarea
                  rows={3}
                  value={envSignificance}
                  onChange={(e) => setEnvSignificance(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Confidence and uncertainty (one item per line)
                <textarea
                  rows={3}
                  value={uncertainty}
                  onChange={(e) => setUncertainty(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Recommended inspection (one item per line)
                <textarea
                  rows={3}
                  value={inspection}
                  onChange={(e) => setInspection(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Recommended corrective actions (one item per line)
                <textarea
                  rows={3}
                  value={correctiveActions}
                  onChange={(e) => setCorrectiveActions(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
            </div>

            <label className="mt-3 block max-w-xl text-xs text-ice-300">
              Version change note
              <input
                value={changeNote}
                onChange={(e) => setChangeNote(e.target.value)}
                maxLength={500}
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-1.5 text-xs text-ice-100"
              />
            </label>

            <p className="mt-3 rounded border border-amber-500/30 bg-amber-500/5 p-2 text-[11px] text-amber-100">
              AI-generated draft language and model predictions are not verified facts or confirmed
              environmental violations. Saving edits creates a new version and resets approval.
            </p>
            <div className="mt-3 flex flex-wrap gap-2">
              <Button
                icon={Save}
                onClick={saveEdits}
                disabled={busy || report.state === 'submitted'}
              >
                Save as new version
              </Button>
              <Button variant="outline" icon={Download} onClick={download} disabled={busy}>
                Download PDF (14 sections)
              </Button>
              <Button
                variant="secondary"
                size="sm"
                onClick={() => setShowRawJson((prev) => !prev)}
              >
                {showRawJson ? 'Hide raw JSON' : 'Show raw JSON'}
              </Button>
            </div>
          </Card>

          <div className="grid gap-4 lg:grid-cols-[1.3fr_0.7fr]">
            <Card>
              <CardHeader
                title="All 14 report sections"
                subtitle="Rendered directly from the persisted report document and included in the PDF."
              />
              <div className="mt-3 space-y-3">
                {sections.map(([heading, value]) => (
                  <div
                    key={heading}
                    className="rounded-md border border-ocean-700 bg-ocean-900/60 p-3"
                  >
                    <h3 className="mb-1.5 text-xs font-semibold text-cyan-200">{heading}</h3>
                    {renderSectionValue(value)}
                  </div>
                ))}
              </div>
              {showRawJson && (
                <pre className="mt-4 max-h-[420px] overflow-auto whitespace-pre-wrap break-words rounded bg-ocean-950 p-3 font-mono text-[10px] leading-relaxed text-ice-200">
                  {JSON.stringify(r, null, 2)}
                </pre>
              )}
            </Card>

            <div className="space-y-4">
              <Card>
                <CardHeader
                  title="Protected human approval"
                  subtitle="Approval is never automatic and never submits to a government portal."
                />
                {r.approval ? (
                  <div className="mt-3 rounded border border-teal-500/35 bg-teal-500/10 p-2.5 text-xs text-teal-100">
                    <div>
                      <strong>Approved:</strong>{' '}
                      {String(r.approval.approved_at || '').slice(0, 19).replace('T', ' ')} UTC
                    </div>
                    <div className="mt-1 text-[11px]">{r.approval.note}</div>
                  </div>
                ) : (
                  <div className="mt-3 rounded border border-amber-500/30 bg-amber-500/5 p-2 text-[11px] text-amber-100">
                    Not yet approved by a human reviewer.
                  </div>
                )}
                <label className="mt-3 block text-xs text-ice-300">
                  Review / approval note
                  <textarea
                    value={approvalNote}
                    onChange={(e) => setApprovalNote(e.target.value)}
                    rows={3}
                    className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100"
                  />
                </label>
                <Button
                  className="mt-3"
                  icon={Check}
                  onClick={approve}
                  disabled={busy || report.state === 'submitted' || approvalNote.trim().length < 3}
                >
                  Approve report
                </Button>
              </Card>

              <Card>
                <CardHeader
                  icon={History}
                  title="Version history"
                  subtitle={`${versions.length} stored version${versions.length === 1 ? '' : 's'}`}
                />
                <div className="mt-3 space-y-2">
                  {versions.length > 0 ? (
                    versions.map((ver) => (
                      <div
                        key={ver.id || ver.version}
                        className="rounded border border-ocean-700 bg-ocean-900/60 p-2.5 text-xs"
                      >
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-ice-100">Version {ver.version}</span>
                          <span className="font-mono text-[10px] text-ice-400">
                            {String(ver.created_at || '').slice(0, 19).replace('T', ' ')} UTC
                          </span>
                        </div>
                        <p className="mt-1 text-[11px] text-ice-300">
                          {ver.change_note || 'Snapshot stored'}
                        </p>
                      </div>
                    ))
                  ) : (
                    <p className="text-xs text-ice-400">No version history returned yet.</p>
                  )}
                </div>
              </Card>
            </div>
          </div>
        </>
      )}
    </div>
  );
}

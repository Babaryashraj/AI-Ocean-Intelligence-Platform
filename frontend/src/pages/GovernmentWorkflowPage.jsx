import { useCallback, useEffect, useState } from 'react';
import { useSearchParams } from 'react-router-dom';
import {
  CheckSquare,
  ClipboardCheck,
  ExternalLink,
  History,
  RefreshCw,
  Send,
  ShieldAlert,
  ShieldCheck,
} from 'lucide-react';
import { usePageMeta } from '../hooks/index.js';
import { PageHeader } from '../components/ui/PageHeader.jsx';
import { Card, CardHeader } from '../components/ui/Card.jsx';
import { Button } from '../components/ui/Button.jsx';
import { Badge } from '../components/ui/Badge.jsx';
import { intelligenceService } from '../services/intelligenceService.js';

const CASE_STATUS_OPTIONS = [
  { value: 'draft', label: 'Draft' },
  { value: 'awaiting_human_review', label: 'Awaiting human review' },
  { value: 'approved', label: 'Approved' },
  { value: 'ready_for_submission', label: 'Ready for submission' },
  { value: 'submitted', label: 'Submitted (requires ack)' },
  { value: 'acknowledgement_received', label: 'Acknowledgement received (requires ack)' },
  { value: 'under_investigation', label: 'Under investigation' },
  { value: 'department_response_received', label: 'Department response received' },
  { value: 'action_in_progress', label: 'Action in progress' },
  { value: 'resolved_awaiting_verification', label: 'Resolved — awaiting verification' },
  { value: 'closed', label: 'Closed (requires human verification)' },
  { value: 'rejected', label: 'Rejected' },
];

function statusBadgeVariant(status) {
  if (status === 'closed' || status === 'resolved_awaiting_verification') return 'teal';
  if (status === 'rejected') return 'red';
  if (status === 'acknowledgement_received' || status === 'submitted' || status === 'under_investigation') return 'cyan';
  return 'amber';
}

export default function GovernmentWorkflowPage({ mode = 'submissions' }) {
  const casesMode = mode === 'cases';
  usePageMeta(casesMode ? 'Case Tracking' : 'Government Submissions');
  const [searchParams] = useSearchParams();

  const [authorities, setAuthorities] = useState([]);
  const [reports, setReports] = useState([]);
  const [cases, setCases] = useState([]);
  const [selectedCase, setSelectedCase] = useState(null);
  const [caseHistory, setCaseHistory] = useState([]);

  const [authorityId, setAuthorityId] = useState('india-cpgrams');
  const [reportId, setReportId] = useState(() => searchParams.get('reportId') || '');
  const [token, setToken] = useState('');

  // Submission readiness checklist (manual confirmation only)
  const [checklist, setChecklist] = useState({
    report_approved: false,
    evidence_reviewed: false,
    jurisdiction_verified: false,
    portal_opened_manually: false,
    acknowledgement_received: false,
  });

  // Actual acknowledgement recording fields
  const [ack, setAck] = useState('');
  const [humanConfirmedSubmission, setHumanConfirmedSubmission] = useState(false);
  const [submittedAt, setSubmittedAt] = useState(() => new Date().toISOString().slice(0, 16));
  const [followUpDate, setFollowUpDate] = useState('');
  const [submissionNote, setSubmissionNote] = useState('');

  // Case status update fields
  const [newStatus, setNewStatus] = useState('under_investigation');
  const [statusNote, setStatusNote] = useState('');
  const [departmentResponse, setDepartmentResponse] = useState('');
  const [caseFollowUp, setCaseFollowUp] = useState('');
  const [resolutionEvidence, setResolutionEvidence] = useState('');
  const [verifiedByHuman, setVerifiedByHuman] = useState(false);
  const [verificationNote, setVerificationNote] = useState('');

  const [error, setError] = useState('');
  const [notice, setNotice] = useState('');
  const [busy, setBusy] = useState(false);

  const loadAuthorities = useCallback(async () => {
    try {
      const authorityData = await intelligenceService.getAuthorities();
      setAuthorities(authorityData.authorities || []);
    } catch (err) {
      setError(err.message || 'Could not load official authority directory.');
    }
  }, []);

  useEffect(() => {
    loadAuthorities();
  }, [loadAuthorities]);

  useEffect(() => {
    const qId = searchParams.get('reportId');
    if (qId) setReportId(qId);
  }, [searchParams]);

  const loadProtectedRecords = async () => {
    if (!token.trim()) {
      setError('Enter the backend action token to load reports and government cases.');
      return;
    }
    setBusy(true);
    setError('');
    try {
      const [caseData, reportData] = await Promise.all([
        intelligenceService.getCases(token),
        intelligenceService.listReports(token),
      ]);
      setCases(caseData.cases || []);
      setReports(reportData.reports || []);
      setNotice(
        `Loaded ${(reportData.reports || []).length} report(s) and ${(caseData.cases || []).length} case(s).`
      );
    } catch (err) {
      setError(err.message || 'Could not load protected records.');
    } finally {
      setBusy(false);
    }
  };

  const inspectCase = async (caseItem) => {
    if (!token.trim()) return;
    setSelectedCase(caseItem);
    setNewStatus(caseItem.status || 'under_investigation');
    setCaseFollowUp(caseItem.follow_up_date ? String(caseItem.follow_up_date).slice(0, 16) : '');
    setResolutionEvidence(caseItem.resolution_evidence || '');
    setVerificationNote(caseItem.verification_note || '');
    setVerifiedByHuman(false);
    try {
      const data = await intelligenceService.getCaseHistory(caseItem.id, token);
      setCaseHistory(data.history || []);
    } catch (err) {
      setError(err.message || 'Could not load case history.');
    }
  };

  const selectedAuthority = authorities.find((item) => item.id === authorityId);
  const selectedReport = reports.find((item) => item.id === reportId.trim());

  const openPortal = () => {
    if (!selectedAuthority?.url) return;
    window.open(selectedAuthority.url, '_blank', 'noopener,noreferrer');
    setChecklist((prev) => ({ ...prev, portal_opened_manually: true }));
    setNotice(
      'Official portal opened in a new tab. Complete login, CAPTCHA, and submission manually there. Enter only the real acknowledgement reference you receive.'
    );
  };

  const handlePrepareCase = async () => {
    if (!reportId.trim() || !token.trim()) {
      setError('Select a report and provide the backend action token first.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const targetStatus =
        selectedReport?.state === 'approved' && checklist.jurisdiction_verified
          ? 'ready_for_submission'
          : 'draft';
      const created = await intelligenceService.createCase(
        {
          report_id: reportId.trim(),
          authority_id: authorityId,
          status: targetStatus,
          note: submissionNote.trim() || 'Prepared via assisted manual workflow (no submission made).',
          follow_up_date: followUpDate ? new Date(followUpDate).toISOString() : null,
          checklist,
        },
        token
      );
      setNotice(
        `Pre-submission case saved for report ${created.report_id} with status "${created.status}". No portal submission was made.`
      );
      await loadProtectedRecords();
    } catch (err) {
      setError(err.message || 'Could not save draft case.');
    } finally {
      setBusy(false);
    }
  };

  const handleRecordAcknowledgement = async (event) => {
    event.preventDefault();
    if (!token.trim() || !reportId.trim() || !ack.trim() || !humanConfirmedSubmission) {
      setError('Report, action token, actual acknowledgement, and explicit human confirmation are required.');
      return;
    }
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const result = await intelligenceService.recordSubmission(
        reportId.trim(),
        {
          authority_id: authorityId,
          acknowledgement_reference: ack.trim(),
          human_confirmed_submission: true,
          submitted_at: new Date(submittedAt).toISOString(),
          idempotency_key: crypto.randomUUID(),
          follow_up_date: followUpDate ? new Date(followUpDate).toISOString() : null,
          submission_note: submissionNote.trim() || null,
        },
        token
      );
      setNotice(
        `Recorded user-supplied acknowledgement ${result.case.acknowledgement_reference}. ` +
          'The platform did NOT contact the government portal.'
      );
      setAck('');
      setHumanConfirmedSubmission(false);
      await loadProtectedRecords();
    } catch (err) {
      setError(err.message || 'Could not record submission acknowledgement.');
    } finally {
      setBusy(false);
    }
  };

  const downloadEvidencePackage = async () => {
    if (!selectedReport || !token.trim()) return;
    setBusy(true);
    setError('');
    try {
      const blob = await intelligenceService.downloadEvidencePackage(selectedReport.id, token);
      const url = URL.createObjectURL(blob);
      const anchor = document.createElement('a');
      anchor.href = url;
      anchor.download = `environmental-evidence-${selectedReport.id}.zip`;
      anchor.click();
      window.setTimeout(() => URL.revokeObjectURL(url), 1000);
      setNotice('Supporting evidence package downloaded. Review its contents before any manual submission.');
    } catch (err) {
      setError(err.message || 'Could not download the evidence package.');
    } finally {
      setBusy(false);
    }
  };

  const handleUpdateCaseStatus = async (event) => {
    event.preventDefault();
    if (!selectedCase || !token.trim()) return;
    setBusy(true);
    setError('');
    setNotice('');
    try {
      const updated = await intelligenceService.updateCaseStatus(
        selectedCase.id,
        {
          status: newStatus,
          note: statusNote.trim(),
          department_response: departmentResponse.trim() || null,
          follow_up_date: caseFollowUp ? new Date(caseFollowUp).toISOString() : null,
          resolution_evidence: resolutionEvidence.trim() || null,
          verified_by_human: verifiedByHuman,
          verification_note: verificationNote.trim() || null,
        },
        token
      );
      setSelectedCase(updated);
      setStatusNote('');
      setDepartmentResponse('');
      setNotice(`Case ${updated.id} updated to "${updated.status}" with audit timestamp.`);
      const [caseData, historyData] = await Promise.all([
        intelligenceService.getCases(token),
        intelligenceService.getCaseHistory(updated.id, token),
      ]);
      setCases(caseData.cases || []);
      setCaseHistory(historyData.history || []);
    } catch (err) {
      setError(err.message || 'Could not update case status.');
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-5">
      <PageHeader
        category="Environmental Intelligence"
        title={casesMode ? 'Case Tracking' : 'Government Submissions'}
        description="India-scoped assisted manual workflow (CPGRAMS, CPCB PWM). No undocumented government API, automated login, CAPTCHA bypass, or fabricated submission acknowledgements."
        statusBadge={<Badge variant="cyan">Assisted Manual Only</Badge>}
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

      {/* Token & Protected Load Bar */}
      <Card>
        <CardHeader
          title="Protected workflow access"
          subtitle="Click 'Load reports & cases' after entering your token. Token stays in memory only."
        />
        <div className="mt-3 flex flex-wrap items-end gap-3">
          <label className="min-w-[260px] flex-1 text-xs text-ice-300">
            Backend action token (INTELLIGENCE_API_TOKEN)
            <input
              type="password"
              autoComplete="off"
              value={token}
              onChange={(e) => setToken(e.target.value)}
              placeholder="Paste backend action token"
              className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
            />
          </label>
          <Button
            icon={RefreshCw}
            onClick={loadProtectedRecords}
            disabled={busy || !token.trim()}
          >
            {busy ? 'Loading…' : 'Load reports & cases'}
          </Button>
        </div>
      </Card>

      {/* Official Indian Portal Directory */}
      <Card>
        <CardHeader
          icon={ShieldCheck}
          title="Verified Indian official grievance channels"
          subtitle="Jurisdiction must be confirmed manually on the official portal before submission."
        />
        <div className="mt-3 grid gap-3 md:grid-cols-2">
          {authorities.map((item) => (
            <div key={item.id} className="rounded border border-ocean-700 bg-ocean-900/70 p-3">
              <div className="flex items-start justify-between gap-2">
                <strong className="text-xs text-ice-100">{item.name}</strong>
                <Badge variant="cyan">Assisted Manual</Badge>
              </div>
              <p className="mt-1 text-[11px] text-cyan-200">{item.category}</p>
              <p className="mt-1.5 text-[11px] text-ice-300">{item.jurisdiction}</p>
              <p className="mt-1.5 text-[11px] text-ice-400">{item.responsibility_note}</p>
              <a
                href={item.source_url}
                target="_blank"
                rel="noreferrer"
                className="mt-2 inline-flex items-center gap-1 text-[11px] text-cyan-300 underline"
              >
                Open official portal <ExternalLink className="h-3 w-3" />
              </a>
            </div>
          ))}
        </div>
      </Card>

      {!casesMode && (
        <Card>
          <CardHeader
            icon={Send}
            title="Submission readiness & manual acknowledgement record"
            subtitle="Prepare a pre-submission case draft, open the official portal manually, and record only a real acknowledgement received from that portal."
          />

          <form onSubmit={handleRecordAcknowledgement} className="mt-4 space-y-4">
            <div className="grid gap-3 md:grid-cols-2">
              <label className="text-xs text-ice-300">
                Select a saved report
                <select
                  value={reportId}
                  onChange={(e) => { setReportId(e.target.value); setHumanConfirmedSubmission(false); }}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                  disabled={!reports.length}
                >
                  <option value="">{reports.length ? '-- Choose a report --' : 'Load reports using the action token above'}</option>
                  {reports.map((r) => (
                    <option key={r.id} value={r.id}>
                      {r.incident_title} · v{r.version} · {r.state} ({r.id.slice(0, 8)})
                    </option>
                  ))}
                </select>
              </label>

              <label className="text-xs text-ice-300">
                Official Indian channel
                <select
                  value={authorityId}
                  onChange={(e) => { setAuthorityId(e.target.value); setHumanConfirmedSubmission(false); }}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                >
                  {authorities.map((item) => (
                    <option key={item.id} value={item.id}>
                      {item.name}
                    </option>
                  ))}
                </select>
              </label>
            </div>

            {selectedReport && (
              <div className="rounded border border-ocean-700 bg-ocean-900/60 p-2.5 text-xs text-ice-200">
                Selected report state: <Badge variant={selectedReport.state === 'approved' ? 'teal' : 'amber'}>{selectedReport.state}</Badge>{' '}
                · v{selectedReport.version}
                {selectedReport.state !== 'approved' && selectedReport.state !== 'submitted' && (
                  <span className="ml-2 text-amber-200">
                    Must be human-approved in AI Report Center before recording submission.
                  </span>
                )}
              </div>
            )}

            {selectedReport && (
              <Button type="button" variant="outline" icon={ClipboardCheck} onClick={downloadEvidencePackage} disabled={busy || !token.trim()}>
                Download supporting evidence package
              </Button>
            )}

            {/* Readiness checklist */}
            <div className="rounded border border-ocean-700 bg-ocean-950/60 p-3">
              <div className="mb-2 flex items-center gap-2 text-xs font-semibold text-ice-100">
                <CheckSquare className="h-4 w-4 text-cyan-300" />
                Submission readiness checklist
              </div>
              <div className="grid gap-2 sm:grid-cols-2 text-xs text-ice-300">
                {[
                  ['report_approved', 'Report reviewed and approved by a human'],
                  ['evidence_reviewed', 'Source model outputs & limitations checked'],
                  ['jurisdiction_verified', 'Competent authority & jurisdiction verified'],
                  ['portal_opened_manually', 'Official portal opened & submitted manually'],
                  ['acknowledgement_received', 'Actual acknowledgement reference obtained'],
                ].map(([key, label]) => (
                  <label key={key} className="flex items-center gap-2">
                    <input
                      type="checkbox"
                      checked={Boolean(checklist[key])}
                      onChange={(e) =>
                        setChecklist((prev) => ({ ...prev, [key]: e.target.checked }))
                      }
                      className="accent-cyan-400"
                    />
                    <span>{label}</span>
                  </label>
                ))}
              </div>
            </div>

            <div className="grid gap-3 md:grid-cols-3">
              <label className="text-xs text-ice-300">
                Actual acknowledgement reference
                <input
                  value={ack}
                  onChange={(e) => { setAck(e.target.value); setHumanConfirmedSubmission(false); }}
                  placeholder="Only enter reference issued by portal"
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Actual submission date & time
                <input
                  type="datetime-local"
                  value={submittedAt}
                  onChange={(e) => setSubmittedAt(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
              <label className="text-xs text-ice-300">
                Follow-up date (optional)
                <input
                  type="datetime-local"
                  value={followUpDate}
                  onChange={(e) => setFollowUpDate(e.target.value)}
                  className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                />
              </label>
            </div>

            <label className="block text-xs text-ice-300">
              Submission / preparation notes
              <textarea
                rows={2}
                value={submissionNote}
                onChange={(e) => setSubmissionNote(e.target.value)}
                placeholder="Notes for audit trail (jurisdiction check, attachments uploaded manually, etc.)"
                className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
              />
            </label>

            <label className="flex items-start gap-2 rounded border border-amber-500/30 bg-amber-500/5 p-3 text-xs text-ice-200">
              <input type="checkbox" checked={humanConfirmedSubmission} onChange={(e) => setHumanConfirmedSubmission(e.target.checked)} className="mt-0.5 accent-amber-400" />
              <span>I personally completed the submission on the official channel and received the acknowledgement reference entered above. The platform did not submit it.</span>
            </label>

            <div className="flex flex-wrap gap-2">
              <Button
                type="button"
                variant="outline"
                icon={ExternalLink}
                onClick={openPortal}
                disabled={!selectedAuthority}
              >
                Open official portal
              </Button>
              <Button
                type="button"
                variant="secondary"
                icon={ClipboardCheck}
                onClick={handlePrepareCase}
                disabled={busy || !reportId.trim() || !token.trim()}
              >
                Save draft / ready case
              </Button>
              <Button
                type="submit"
                icon={Send}
                disabled={busy || !ack.trim() || !reportId.trim() || !token.trim() || !humanConfirmedSubmission}
              >
                {busy ? 'Recording…' : 'Record actual acknowledgement'}
              </Button>
            </div>
          </form>

          <p className="mt-3 text-[11px] text-amber-100">
            Never enter a fabricated acknowledgement number. This application cannot verify external
            government portal status directly.
          </p>
        </Card>
      )}

      {/* Government cases list + detailed tracking */}
      <div className={casesMode ? 'grid gap-4 lg:grid-cols-[1fr_1fr]' : ''}>
        <Card>
          <CardHeader
            title="Government cases"
            subtitle={`${cases.length} persisted record${cases.length === 1 ? '' : 's'} in MongoDB`}
          />
          <div className="mt-3 space-y-2">
            {cases.length > 0 ? (
              cases.map((item) => (
                <button
                  key={item.id}
                  type="button"
                  onClick={() => inspectCase(item)}
                  className={`w-full rounded border p-3 text-left text-xs transition-colors ${
                    selectedCase?.id === item.id
                      ? 'border-cyan-400 bg-cyan-500/10'
                      : 'border-ocean-700 bg-ocean-900/60 hover:border-ocean-500'
                  }`}
                >
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ice-100">
                      {item.incident_title || item.report_id?.slice(0, 12)}
                    </span>
                    <Badge variant={statusBadgeVariant(item.status)}>{item.status}</Badge>
                  </div>
                  <div className="mt-1 grid gap-1 text-[11px] text-ice-300 sm:grid-cols-2">
                    <span>Authority: {item.authority_name}</span>
                    <span className="font-mono">
                      Ack: {item.acknowledgement_reference || 'Not submitted yet'}
                    </span>
                  </div>
                  <div className="mt-1 font-mono text-[10px] text-ice-400">
                    Case/Report: {item.id} · Updated: {String(item.updated_at || '').slice(0, 19).replace('T', ' ')} UTC
                  </div>
                </button>
              ))
            ) : (
              <p className="text-xs text-ice-400">
                {token.trim()
                  ? 'No government cases loaded. Click "Load reports & cases" or prepare a draft case.'
                  : 'Enter the backend action token and click "Load reports & cases".'}
              </p>
            )}
          </div>
        </Card>

        {casesMode && (
          <Card>
            <CardHeader
              icon={History}
              title={selectedCase ? `Update & audit: ${selectedCase.id.slice(0, 8)}` : 'Select a case to manage'}
              subtitle="Lifecycle updates preserve full status history, department replies, and verification requirements."
            />
            {selectedCase ? (
              <div className="mt-3 space-y-4">
                <form onSubmit={handleUpdateCaseStatus} className="space-y-3">
                  <div className="grid gap-3 sm:grid-cols-2">
                    <label className="text-xs text-ice-300">
                      New status
                      <select
                        value={newStatus}
                        onChange={(e) => setNewStatus(e.target.value)}
                        className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                      >
                        {CASE_STATUS_OPTIONS.map((opt) => (
                          <option key={opt.value} value={opt.value}>
                            {opt.label}
                          </option>
                        ))}
                      </select>
                    </label>
                    <label className="text-xs text-ice-300">
                      Follow-up date
                      <input
                        type="datetime-local"
                        value={caseFollowUp}
                        onChange={(e) => setCaseFollowUp(e.target.value)}
                        className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                      />
                    </label>
                  </div>

                  <label className="block text-xs text-ice-300">
                    Status transition note
                    <input
                      value={statusNote}
                      onChange={(e) => setStatusNote(e.target.value)}
                      placeholder="Reason or observation for this transition"
                      className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                    />
                  </label>

                  <label className="block text-xs text-ice-300">
                    Department response / communication
                    <textarea
                      rows={2}
                      value={departmentResponse}
                      onChange={(e) => setDepartmentResponse(e.target.value)}
                      placeholder="Record official communication received from the authority"
                      className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                    />
                  </label>

                  <label className="block text-xs text-ice-300">
                    Resolution evidence reference (required to close)
                    <input
                      value={resolutionEvidence}
                      onChange={(e) => setResolutionEvidence(e.target.value)}
                      placeholder="Field verification report, photo reference, or official closure order"
                      className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                    />
                  </label>

                  <label className="flex items-center gap-2 text-xs text-ice-200">
                    <input
                      type="checkbox"
                      checked={verifiedByHuman}
                      onChange={(e) => setVerifiedByHuman(e.target.checked)}
                      className="accent-teal-400"
                    />
                    <span>I verify this update (required before closing a case)</span>
                  </label>

                  {verifiedByHuman && (
                    <label className="block text-xs text-ice-300">
                      Human verification note
                      <input
                        value={verificationNote}
                        onChange={(e) => setVerificationNote(e.target.value)}
                        placeholder="Summary of independent verification"
                        className="mt-1 w-full rounded border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100"
                      />
                    </label>
                  )}

                  <Button type="submit" disabled={busy}>
                    {busy ? 'Saving…' : 'Save status update'}
                  </Button>
                </form>

                <div className="border-t border-ocean-700 pt-3">
                  <h4 className="mb-2 text-xs font-semibold text-ice-100">
                    Status audit trail ({caseHistory.length})
                  </h4>
                  <div className="max-h-64 space-y-2 overflow-auto">
                    {caseHistory.length > 0 ? (
                      caseHistory.map((h) => (
                        <div
                          key={h.id}
                          className="rounded border border-ocean-700 bg-ocean-900/60 p-2 text-[11px]"
                        >
                          <div className="flex flex-wrap items-center justify-between gap-2">
                            <span className="font-semibold text-cyan-200">
                              {h.previous_status ? `${h.previous_status} → ` : ''}
                              {h.status}
                            </span>
                            <span className="font-mono text-[10px] text-ice-400">
                              {String(h.at || '').slice(0, 19).replace('T', ' ')} UTC
                            </span>
                          </div>
                          {h.note && <p className="mt-1 text-ice-200">{h.note}</p>}
                          {h.department_response && (
                            <p className="mt-1 text-teal-200">
                              Dept response: {h.department_response}
                            </p>
                          )}
                          {h.resolution_evidence && (
                            <p className="mt-1 text-amber-200">
                              Resolution evidence: {h.resolution_evidence}
                            </p>
                          )}
                          <div className="mt-0.5 text-[10px] text-ice-400">
                            Source: {h.source} {h.verified_by_human ? '· Human verified' : ''}
                          </div>
                        </div>
                      ))
                    ) : (
                      <p className="text-xs text-ice-400">No status history entries recorded yet.</p>
                    )}
                  </div>
                </div>
              </div>
            ) : (
              <p className="mt-3 text-xs text-ice-400">
                Click any case on the left to inspect its status audit trail, department replies,
                and resolution evidence.
              </p>
            )}
          </Card>
        )}
      </div>
    </div>
  );
}

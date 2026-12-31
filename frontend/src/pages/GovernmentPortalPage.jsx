import { useCallback, useEffect, useState } from 'react';
import { Link, useNavigate } from 'react-router-dom';
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  ClipboardCheck,
  Download,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  MapPin,
  MessageSquare,
  RefreshCw,
  ShieldCheck,
  Upload,
  Users,
} from 'lucide-react';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { governmentService } from '../services/governmentService.js';
import { portalService } from '../services/portalService.js';

const card = 'rounded-xl border border-ocean-700 bg-ocean-900/85 p-5 sm:p-6';
const inputCls =
  'w-full rounded-lg border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100 placeholder:text-ice-400/70 focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400';
const labelCls = 'grid gap-1 text-xs font-medium text-ice-200';
const primaryBtn =
  'inline-flex items-center justify-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-ocean-950 transition-colors hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60';
const secondaryBtn =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-ocean-600 bg-ocean-850 px-3 py-1.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/50 hover:text-cyan-300 disabled:cursor-not-allowed disabled:opacity-60';

function StatusBadge({ status }) {
  const palette = {
    submitted: 'border-cyan-500/40 bg-cyan-500/10 text-cyan-200',
    under_review: 'border-amber-500/40 bg-amber-500/10 text-amber-200',
    acknowledged: 'border-sky-500/40 bg-sky-500/10 text-sky-200',
    assigned: 'border-indigo-500/40 bg-indigo-500/10 text-indigo-200',
    investigation: 'border-purple-500/40 bg-purple-500/10 text-purple-200',
    action_taken: 'border-teal-500/40 bg-teal-500/10 text-teal-200',
    resolved: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200',
    rejected: 'border-red-500/40 bg-red-500/10 text-red-200',
  };
  return (
    <span className={`rounded border px-2 py-0.5 font-mono text-[10px] whitespace-nowrap ${palette[status] || 'border-ocean-600 bg-ocean-950 text-ice-300'}`}>
      {String(status || 'unknown').replaceAll('_', ' ')}
    </span>
  );
}

function Notice({ feedback }) {
  if (!feedback?.message) return null;
  const isErr = feedback.kind === 'error';
  return (
    <div
      role={isErr ? 'alert' : 'status'}
      className={`flex items-start gap-2 rounded-lg border p-3 text-xs ${
        isErr ? 'border-red-500/40 bg-red-500/10 text-red-200' : 'border-teal-500/40 bg-teal-500/10 text-teal-200'
      }`}
    >
      {isErr ? <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />}
      <span>{feedback.message}</span>
    </div>
  );
}

export default function GovernmentPortalPage() {
  const { user, token, logout } = useIdentity();
  const navigate = useNavigate();

  const role = user?.role || '';
  const isGovAdmin = role === 'government_admin';
  const isPlatformAdmin = role === 'platform_admin';
  const canManageOrg = isGovAdmin && Boolean(user?.organization_id);
  const canAssign = isGovAdmin || isPlatformAdmin;
  const canSetPriority = isGovAdmin || role === 'government_officer' || isPlatformAdmin;
  const canResolve = role === 'resolution_verifier' || isGovAdmin || isPlatformAdmin;
  const canViewAudit = isGovAdmin || isPlatformAdmin;

  const [tab, setTab] = useState('dashboard');
  const [dashboard, setDashboard] = useState(null);
  const [cases, setCases] = useState([]);
  const [selectedCase, setSelectedCase] = useState(null);
  const [officers, setOfficers] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [feedback, setFeedback] = useState({ kind: '', message: '' });
  const [busy, setBusy] = useState(false);

  const [filters, setFilters] = useState({
    status: 'all',
    priority: 'all',
    assigned: 'all',
    routing_status: 'all',
    q: '',
  });

  // Case management action state
  const [ackNote, setAckNote] = useState('Incident acknowledged for authorized review.');
  const [assignOfficerId, setAssignOfficerId] = useState('');
  const [assignNote, setAssignNote] = useState('');
  const [priorityForm, setPriorityForm] = useState({ priority: 'medium', reason: '' });
  const [statusForm, setStatusForm] = useState({ status: '', comment: '' });
  const [verifyNotes, setVerifyNotes] = useState({});
  const [fieldFile, setFieldFile] = useState(null);
  const [fieldRole, setFieldRole] = useState('field_inspection');
  const [fieldCaption, setFieldCaption] = useState('');
  const [remarkForm, setRemarkForm] = useState({ remark: '', public_visible: true });
  const [actionForm, setActionForm] = useState({
    action_type: 'field_inspection',
    summary: '',
    advance_status: true,
  });
  const [evidenceReqMsg, setEvidenceReqMsg] = useState('');
  const [adapters, setAdapters] = useState([]);
  const [selectedAdapterId, setSelectedAdapterId] = useState('cpgrams_manual');
  const [submissionPkg, setSubmissionPkg] = useState(null);
  const [resolutionReport, setResolutionReport] = useState(null);

  // Organization & officers admin state
  const [inviteForm, setInviteForm] = useState({
    full_name: '',
    email: '',
    role: 'government_officer',
    state: user?.organization?.state || '',
    district: user?.organization?.district || '',
  });
  const [editingOfficer, setEditingOfficer] = useState(null);
  const [jurisdictionText, setJurisdictionText] = useState('');
  const [jurisdictionNote, setJurisdictionNote] = useState('');
  const [suspendReasons, setSuspendReasons] = useState({});

  const loadDashboardAndCases = useCallback(async () => {
    if (!token) return;
    try {
      const [dashRes, caseRes] = await Promise.all([
        governmentService.getDashboard(token),
        governmentService.listCases(token, filters),
      ]);
      setDashboard(dashRes);
      setCases(caseRes.incidents || []);
      if (dashRes?.organization?.jurisdiction && !jurisdictionText) {
        setJurisdictionText(JSON.stringify(dashRes.organization.jurisdiction, null, 2));
      }
      governmentService
        .getSubmissionAdapters(token)
        .then((res) => setAdapters(res.adapters || []))
        .catch(() => {});
      if (dashRes?.organization?.jurisdiction_source_note && !jurisdictionNote) {
        setJurisdictionNote(dashRes.organization.jurisdiction_source_note);
      }
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  }, [token, filters, jurisdictionText, jurisdictionNote]);

  const loadOrgAndAudit = useCallback(async () => {
    if (!token) return;
    try {
      if (canManageOrg) {
        const offRes = await governmentService.listOfficers(user.organization_id, token);
        setOfficers(offRes.officers || []);
      }
      if (canViewAudit) {
        const logRes = await governmentService.listAuditLogs(token, 100);
        setAuditLogs(logRes.audit_logs || []);
      }
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  }, [token, canManageOrg, canViewAudit, user?.organization_id]);

  useEffect(() => {
    loadDashboardAndCases();
  }, [loadDashboardAndCases]);

  useEffect(() => {
    loadOrgAndAudit();
  }, [loadOrgAndAudit]);

  const openCase = async (incidentId) => {
    try {
      const detail = await governmentService.getCaseDetail(incidentId, token);
      setSelectedCase(detail);
      setPriorityForm({ priority: detail.priority || 'medium', reason: '' });
      const next = detail.allowed_next_statuses || [];
      setStatusForm({ status: next[0] || '', comment: '' });
      setTab('cases');
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const refreshSelected = async () => {
    await loadDashboardAndCases();
    if (selectedCase?.id) {
      const detail = await governmentService.getCaseDetail(selectedCase.id, token);
      setSelectedCase(detail);
      const next = detail.allowed_next_statuses || [];
      setStatusForm((p) => ({ ...p, status: next.includes(p.status) ? p.status : next[0] || '' }));
    }
    if (canViewAudit) {
      const logRes = await governmentService.listAuditLogs(token, 100);
      setAuditLogs(logRes.audit_logs || []);
    }
  };

  const runAction = async (fn, successMsg) => {
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      await fn();
      setFeedback({ kind: 'success', message: successMsg });
      await refreshSelected();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const activeOfficers = officers.filter((o) => o.account_status === 'active');
  const counts = dashboard?.counts || {};
  const orgSummary = dashboard?.organization;

  const tabs = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'cases', label: `Case Queue (${cases.length})`, icon: ClipboardCheck },
    ...(canManageOrg ? [{ id: 'organization', label: `Officers & Jurisdiction (${officers.length})`, icon: Users }] : []),
    ...(canViewAudit ? [{ id: 'audit', label: 'Audit Log', icon: History }] : []),
  ];

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Header */}
      <section className={card}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-[10px] font-mono uppercase tracking-wider">
              <span className="rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 text-cyan-300">
                {role.replaceAll('_', ' ')}
              </span>
              {orgSummary?.pilot_label && (
                <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 text-amber-200">
                  Pilot organization
                </span>
              )}
              {orgSummary && (
                <span
                  className={`rounded border px-2 py-0.5 ${
                    orgSummary.jurisdiction_verified
                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
                      : 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                  }`}
                >
                  {orgSummary.has_geojson_jurisdiction
                    ? orgSummary.jurisdiction_verified
                      ? 'GeoJSON verified'
                      : 'GeoJSON pending verification'
                    : 'No GeoJSON boundary'}
                </span>
              )}
            </div>
            <h1 className="mt-1.5 text-2xl font-semibold text-ice-100">
              Government Case Management Portal
            </h1>
            <p className="mt-1 text-xs text-ice-300">
              {user?.full_name} ({user?.email})
              {orgSummary ? ` · ${orgSummary.department_name} (${orgSummary.district}, ${orgSummary.state})` : ''}
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            {isPlatformAdmin && (
              <Link className={primaryBtn} to="/admin/organizations">
                <ShieldCheck className="h-3.5 w-3.5" /> Admin Console
              </Link>
            )}
            <button
              type="button"
              className={secondaryBtn}
              onClick={() => {
                loadDashboardAndCases();
                loadOrgAndAudit();
              }}
            >
              <RefreshCw className="h-3.5 w-3.5" /> Refresh
            </button>
            <button
              type="button"
              className={secondaryBtn}
              onClick={async () => {
                await logout();
                navigate('/login');
              }}
            >
              <LogOut className="h-3.5 w-3.5" /> Sign out
            </button>
          </div>
        </div>

        <div className="mt-5 flex flex-wrap gap-2 border-t border-ocean-700 pt-4" role="tablist">
          {tabs.map((item) => {
            const Icon = item.icon;
            const active = tab === item.id;
            return (
              <button
                key={item.id}
                role="tab"
                aria-selected={active}
                type="button"
                onClick={() => setTab(item.id)}
                className={`inline-flex items-center gap-1.5 rounded-lg border px-3 py-1.5 text-xs font-medium transition-colors ${
                  active
                    ? 'border-cyan-400/60 bg-cyan-500/15 text-cyan-200'
                    : 'border-ocean-700 bg-ocean-950/60 text-ice-300 hover:border-ocean-500 hover:text-ice-100'
                }`}
              >
                <Icon className="h-3.5 w-3.5" />
                {item.label}
              </button>
            );
          })}
        </div>
      </section>

      <Notice feedback={feedback} />

      {/* DASHBOARD TAB */}
      {tab === 'dashboard' && (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-4">
            {[
              ['Total Incoming', counts.total_incoming ?? 0, 'text-cyan-300'],
              ['Pending Acknowledgement', counts.pending_acknowledgement ?? 0, 'text-amber-300'],
              ['Assigned Incidents', counts.assigned ?? 0, 'text-indigo-300'],
              ['Active Investigations', counts.active_investigations ?? 0, 'text-purple-300'],
              ['Action Taken', counts.action_taken ?? 0, 'text-teal-300'],
              ['Resolved Cases', counts.resolved ?? 0, 'text-emerald-300'],
              ['Rejected Cases', counts.rejected ?? 0, 'text-red-300'],
              ...(isPlatformAdmin
                ? [['Manual Routing Needed', counts.manual_routing_required ?? 0, 'text-amber-200']]
                : []),
            ].map(([label, val, color]) => (
              <div key={label} className="rounded-xl border border-ocean-700 bg-ocean-900/85 p-4">
                <div className="text-[11px] font-medium text-ice-400">{label}</div>
                <div className={`mt-1 font-mono text-2xl font-semibold tabular-nums ${color}`}>{val}</div>
              </div>
            ))}
          </div>

          <div className="grid gap-5 lg:grid-cols-3">
            <section className={card}>
              <h2 className="text-sm font-semibold text-ice-100">Cases by Category</h2>
              <ul className="mt-3 space-y-2 text-xs">
                {Object.entries(dashboard?.by_category || {}).length === 0 ? (
                  <li className="text-ice-400">No cases in scope yet.</li>
                ) : (
                  Object.entries(dashboard.by_category).map(([cat, count]) => (
                    <li key={cat} className="flex items-center justify-between border-b border-ocean-700/60 pb-1.5">
                      <span className="text-ice-200">{cat.replaceAll('_', ' ')}</span>
                      <span className="font-mono text-cyan-300">{count}</span>
                    </li>
                  ))
                )}
              </ul>
            </section>

            <section className={card}>
              <h2 className="text-sm font-semibold text-ice-100">Cases by Location</h2>
              <ul className="mt-3 space-y-2 text-xs">
                {Object.entries(dashboard?.by_location || {}).length === 0 ? (
                  <li className="text-ice-400">No location entries yet.</li>
                ) : (
                  Object.entries(dashboard.by_location).map(([loc, count]) => (
                    <li key={loc} className="flex items-center justify-between border-b border-ocean-700/60 pb-1.5">
                      <span className="flex items-center gap-1.5 text-ice-200">
                        <MapPin className="h-3 w-3 text-cyan-400" /> {loc}
                      </span>
                      <span className="font-mono text-cyan-300">{count}</span>
                    </li>
                  ))
                )}
              </ul>
            </section>

            <section className={card}>
              <h2 className="text-sm font-semibold text-ice-100">Recent Activity</h2>
              {(dashboard?.recent_activity || []).length === 0 ? (
                <p className="mt-3 text-xs text-ice-400">No recent activity.</p>
              ) : (
                <ul className="mt-3 space-y-2.5 text-xs">
                  {dashboard.recent_activity.slice(0, 8).map((ev) => (
                    <li key={ev.id} className="border-b border-ocean-700/60 pb-2">
                      <div className="flex items-center justify-between gap-2">
                        <StatusBadge status={ev.status} />
                        <span className="font-mono text-[10px] text-ice-400">
                          {String(ev.created_at || '').slice(0, 16).replace('T', ' ')}
                        </span>
                      </div>
                      <p className="mt-1 text-[11px] text-ice-300">{ev.comment}</p>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}

      {/* CASES TAB */}
      {tab === 'cases' && (
        <div className="space-y-4">
          <section className={card}>
            <div className="grid gap-2 sm:grid-cols-5">
              <input
                className={inputCls}
                placeholder="Search title, ID, location…"
                value={filters.q}
                onChange={(e) => setFilters((p) => ({ ...p, q: e.target.value }))}
              />
              <select
                className={inputCls}
                value={filters.status}
                onChange={(e) => setFilters((p) => ({ ...p, status: e.target.value }))}
              >
                <option value="all">All statuses</option>
                {['submitted', 'under_review', 'acknowledged', 'assigned', 'investigation', 'action_taken', 'resolved', 'rejected'].map((st) => (
                  <option key={st} value={st}>{st.replaceAll('_', ' ')}</option>
                ))}
              </select>
              <select
                className={inputCls}
                value={filters.priority}
                onChange={(e) => setFilters((p) => ({ ...p, priority: e.target.value }))}
              >
                <option value="all">All priorities</option>
                {['low', 'medium', 'high', 'critical'].map((pr) => (
                  <option key={pr} value={pr}>{pr}</option>
                ))}
              </select>
              <select
                className={inputCls}
                value={filters.assigned}
                onChange={(e) => setFilters((p) => ({ ...p, assigned: e.target.value }))}
              >
                <option value="all">All assignments</option>
                <option value="me">Assigned to me</option>
                <option value="assigned">Assigned</option>
                <option value="unassigned">Unassigned</option>
              </select>
              <select
                className={inputCls}
                value={filters.routing_status}
                onChange={(e) => setFilters((p) => ({ ...p, routing_status: e.target.value }))}
              >
                <option value="all">All routing states</option>
                <option value="routed">Routed</option>
                <option value="manual_routing_required">Manual routing required</option>
              </select>
            </div>
          </section>

          <div className="grid gap-5 lg:grid-cols-12">
            <section className={`${card} lg:col-span-4`}>
              <h2 className="text-sm font-semibold text-ice-100">Authorized Cases ({cases.length})</h2>
              {cases.length === 0 ? (
                <p className="mt-3 text-xs text-ice-400">No cases match these filters in your authorized scope.</p>
              ) : (
                <ul className="mt-3 space-y-2">
                  {cases.map((inc) => (
                    <li key={inc.id}>
                      <button
                        type="button"
                        onClick={() => openCase(inc.id)}
                        className={`w-full rounded-lg border p-3 text-left text-xs transition-colors ${
                          selectedCase?.id === inc.id
                            ? 'border-cyan-400/60 bg-cyan-500/10'
                            : 'border-ocean-700 bg-ocean-950/60 hover:border-ocean-500'
                        }`}
                      >
                        <div className="flex items-start justify-between gap-2">
                          <span className="font-semibold text-ice-100">{inc.title}</span>
                          <StatusBadge status={inc.state} />
                        </div>
                        <div className="mt-1 flex flex-wrap gap-1.5 text-[10px] text-ice-400">
                          <span>{inc.category_label || inc.category}</span>
                          {inc.priority && <span className="text-amber-300 uppercase">· {inc.priority}</span>}
                          {inc.routing_status === 'manual_routing_required' && !inc.assigned_organization_id && (
                            <span className="text-red-300">· needs routing</span>
                          )}
                        </div>
                      </button>
                    </li>
                  ))}
                </ul>
              )}
            </section>

            <section className={`${card} lg:col-span-8`}>
              {!selectedCase ? (
                <p className="text-xs text-ice-400">
                  Select a case to verify evidence, inspect AI reports, acknowledge, assign officers, record field actions, add remarks, or update resolution status.
                </p>
              ) : (
                <div className="space-y-5 text-xs">
                  <div className="flex flex-wrap items-start justify-between gap-2 border-b border-ocean-700 pb-3">
                    <div>
                      <h2 className="text-lg font-semibold text-ice-100">{selectedCase.title}</h2>
                      <p className="font-mono text-[10px] text-ice-400">
                        ID: {selectedCase.id} · {selectedCase.category_label || selectedCase.category} ·{' '}
                        {selectedCase.location?.latitude != null
                          ? `${Number(selectedCase.location.latitude).toFixed(4)}, ${Number(selectedCase.location.longitude).toFixed(4)}`
                          : 'No coordinates'}
                      </p>
                      <p className="mt-1 text-[11px] text-ice-300">
                        Org: {selectedCase.assigned_organization_name || 'Unrouted'} · Officer:{' '}
                        {selectedCase.assigned_officer_name || selectedCase.assigned_user_id || 'Unassigned'} · Routing:{' '}
                        {selectedCase.routing_status || 'pending'} ({selectedCase.routing_method || 'n/a'})
                      </p>
                    </div>
                    <div className="flex flex-wrap items-center gap-1.5">
                      <StatusBadge status={selectedCase.state} />
                      {selectedCase.priority && (
                        <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-200 uppercase">
                          {selectedCase.priority}
                        </span>
                      )}
                    </div>
                  </div>

                  <p className="text-ice-200">{selectedCase.description}</p>

                  {/* Quick Acknowledge / Assign / Priority */}
                  <div className="grid gap-3 md:grid-cols-2">
                    {['submitted', 'under_review'].includes(selectedCase.state) && (
                      <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                        <div className="font-semibold text-ice-100">Acknowledge Incident</div>
                        <input
                          className={inputCls}
                          value={ackNote}
                          onChange={(e) => setAckNote(e.target.value)}
                          placeholder="Acknowledgement note"
                        />
                        <button
                          type="button"
                          disabled={busy}
                          className={primaryBtn}
                          onClick={() =>
                            runAction(
                              () => governmentService.acknowledgeCase(selectedCase.id, ackNote, token),
                              'Incident acknowledged and reporter notified.'
                            )
                          }
                        >
                          Acknowledge
                        </button>
                      </div>
                    )}

                    {canAssign && (
                      <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                        <div className="font-semibold text-ice-100">Assign Officer</div>
                        {activeOfficers.length === 0 ? (
                          <p className="text-[11px] text-ice-400">
                            {isPlatformAdmin
                              ? 'Use the Organization Admin panel or org admin login to assign officers within an organization.'
                              : 'Invite and activate an officer in the Officers & Jurisdiction tab first.'}
                          </p>
                        ) : (
                          <>
                            <select
                              className={inputCls}
                              value={assignOfficerId}
                              onChange={(e) => setAssignOfficerId(e.target.value)}
                            >
                              <option value="">Select active officer…</option>
                              {activeOfficers.map((o) => (
                                <option key={o.user_id} value={o.user_id}>
                                  {o.full_name || o.email} ({o.role.replaceAll('_', ' ')})
                                </option>
                              ))}
                            </select>
                            <input
                              className={inputCls}
                              placeholder="Assignment note (optional)"
                              value={assignNote}
                              onChange={(e) => setAssignNote(e.target.value)}
                            />
                            <button
                              type="button"
                              disabled={busy || !assignOfficerId}
                              className={primaryBtn}
                              onClick={() =>
                                runAction(
                                  () => governmentService.assignCase(selectedCase.id, assignOfficerId, assignNote, token),
                                  'Case assigned and timeline updated.'
                                )
                              }
                            >
                              Assign officer
                            </button>
                          </>
                        )}
                      </div>
                    )}

                    {canSetPriority && (
                      <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                        <div className="font-semibold text-ice-100">Set Priority</div>
                        <div className="flex gap-2">
                          <select
                            className={`${inputCls} max-w-[120px]`}
                            value={priorityForm.priority}
                            onChange={(e) => setPriorityForm((p) => ({ ...p, priority: e.target.value }))}
                          >
                            <option value="low">Low</option>
                            <option value="medium">Medium</option>
                            <option value="high">High</option>
                            <option value="critical">Critical</option>
                          </select>
                          <input
                            className={inputCls}
                            placeholder="Justification (min 4 chars)"
                            value={priorityForm.reason}
                            onChange={(e) => setPriorityForm((p) => ({ ...p, reason: e.target.value }))}
                          />
                        </div>
                        <button
                          type="button"
                          disabled={busy || priorityForm.reason.trim().length < 4}
                          className={secondaryBtn}
                          onClick={() =>
                            runAction(
                              () => governmentService.setPriority(selectedCase.id, priorityForm.priority, priorityForm.reason, token),
                              'Priority updated.'
                            )
                          }
                        >
                          Update priority
                        </button>
                      </div>
                    )}

                    {/* Status transition */}
                    {(selectedCase.allowed_next_statuses || []).length > 0 && (
                      <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                        <div className="font-semibold text-ice-100">Update Investigation Status</div>
                        <select
                          className={inputCls}
                          value={statusForm.status}
                          onChange={(e) => setStatusForm((p) => ({ ...p, status: e.target.value }))}
                        >
                          {selectedCase.allowed_next_statuses.map((st) => (
                            <option key={st} value={st} disabled={st === 'resolved' && !canResolve}>
                              {st.replaceAll('_', ' ')}{st === 'resolved' && !canResolve ? ' (verifier/admin required)' : ''}
                            </option>
                          ))}
                        </select>
                        <input
                          className={inputCls}
                          placeholder={
                            ['resolved', 'rejected'].includes(statusForm.status)
                              ? 'Mandatory reason (min 4 chars)…'
                              : 'Status update note…'
                          }
                          value={statusForm.comment}
                          onChange={(e) => setStatusForm((p) => ({ ...p, comment: e.target.value }))}
                        />
                        <button
                          type="button"
                          disabled={
                            busy ||
                            !statusForm.status ||
                            (statusForm.status === 'resolved' && !canResolve) ||
                            (['resolved', 'rejected'].includes(statusForm.status) && statusForm.comment.trim().length < 4)
                          }
                          className={primaryBtn}
                          onClick={() =>
                            runAction(
                              () =>
                                governmentService.transitionStatus(
                                  selectedCase.id,
                                  { status: statusForm.status, comment: statusForm.comment },
                                  token
                                ),
                              `Case moved to ${statusForm.status.replaceAll('_', ' ')}.`
                            )
                          }
                        >
                          Transition status
                        </button>
                      </div>
                    )}
                  </div>

                  {/* Evidence Verification & Field Inspection Upload */}
                  <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-4 space-y-3">
                    <div className="font-semibold text-ice-100">Evidence Verification &amp; Field Inspection Uploads</div>
                    {(selectedCase.attachments || []).length === 0 ? (
                      <p className="text-[11px] text-ice-400">No evidence files uploaded yet.</p>
                    ) : (
                      <ul className="divide-y divide-ocean-700/70">
                        {selectedCase.attachments.map((att) => (
                          <li key={att.id} className="space-y-2 py-2.5">
                            <div className="flex flex-wrap items-center justify-between gap-2">
                              <div>
                                <span className="font-medium text-ice-100">{att.original_filename_sanitized}</span>{' '}
                                <span className="rounded border border-sky-500/40 bg-sky-500/10 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">
                                  {String(att.evidence_role || 'reporter_evidence').replaceAll('_', ' ')}
                                </span>{' '}
                                {att.verification_status && (
                                  <span className="rounded border border-teal-500/40 bg-teal-500/10 px-1.5 py-0.5 font-mono text-[10px] text-teal-200">
                                    {att.verification_status}
                                  </span>
                                )}
                                {att.caption && <div className="text-[11px] text-ice-300">{att.caption}</div>}
                                <div className="font-mono text-[10px] text-ice-400">
                                  sha256:{String(att.sha256 || '').slice(0, 12)}… · {Math.round((att.size_bytes || 0) / 1024)} KB
                                  {att.metadata?.width && att.metadata?.height ? ` · ${att.metadata.width}×${att.metadata.height}` : ''}
                                  {att.metadata?.band_count ? ` · ${att.metadata.band_count} bands` : ''}
                                  {att.metadata?.crs ? ` · ${att.metadata.crs}` : ''}
                                </div>
                                {att.metadata?.exif_gps && (
                                  <div className="mt-1 inline-block rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-200">
                                    EXIF GPS (UNVERIFIED — review manually): {att.metadata.exif_gps.latitude}, {att.metadata.exif_gps.longitude}
                                  </div>
                                )}
                                {att.metadata?.exif_datetime && (
                                  <div className="font-mono text-[10px] text-ice-300">
                                    EXIF captured: {att.metadata.exif_datetime}
                                  </div>
                                )}
                              </div>
                              <button
                                type="button"
                                className={secondaryBtn}
                                onClick={() => portalService.downloadAttachment(att.id, att.original_filename_sanitized, token)}
                              >
                                <Download className="h-3.5 w-3.5" /> Download
                              </button>
                            </div>
                            <div className="flex flex-wrap gap-2">
                              <input
                                className={`${inputCls} max-w-xs`}
                                placeholder="Verification note (min 4 chars)"
                                value={verifyNotes[att.id] || ''}
                                onChange={(e) => setVerifyNotes((p) => ({ ...p, [att.id]: e.target.value }))}
                              />
                              {['verified', 'needs_review', 'rejected'].map((st) => (
                                <button
                                  key={st}
                                  type="button"
                                  disabled={busy || (verifyNotes[att.id] || '').trim().length < 4}
                                  className={secondaryBtn}
                                  onClick={() =>
                                    runAction(
                                      () => governmentService.verifyEvidence(selectedCase.id, att.id, st, verifyNotes[att.id], token),
                                      `Evidence marked ${st.replaceAll('_', ' ')}.`
                                    )
                                  }
                                >
                                  Mark {st.replaceAll('_', ' ')}
                                </button>
                              ))}
                            </div>
                          </li>
                        ))}
                      </ul>
                    )}

                    <div className="border-t border-ocean-700 pt-3 flex flex-wrap items-center gap-2">
                      <input
                        type="file"
                        accept=".jpg,.jpeg,.png,.webp,.tif,.tiff"
                        onChange={(e) => setFieldFile(e.target.files?.[0] || null)}
                        className="text-xs text-ice-300"
                      />
                      <select
                        className={`${inputCls} max-w-[160px]`}
                        value={fieldRole}
                        onChange={(e) => setFieldRole(e.target.value)}
                      >
                        <option value="field_inspection">Field inspection</option>
                        <option value="before_evidence">Before evidence</option>
                        <option value="after_evidence">After evidence</option>
                      </select>
                      <input
                        className={`${inputCls} max-w-xs`}
                        placeholder="Caption (optional)"
                        value={fieldCaption}
                        onChange={(e) => setFieldCaption(e.target.value)}
                      />
                      <button
                        type="button"
                        disabled={busy || !fieldFile}
                        className={primaryBtn}
                        onClick={() =>
                          runAction(async () => {
                            await governmentService.uploadFieldEvidence(selectedCase.id, fieldFile, fieldRole, fieldCaption, token);
                            setFieldFile(null);
                            setFieldCaption('');
                          }, 'Field evidence uploaded and synced to timeline.')
                        }
                      >
                        <Upload className="h-3.5 w-3.5" /> Upload field evidence
                      </button>
                    </div>
                  </div>

                  {/* AI Reports Review */}
                  {(selectedCase.reports || []).length > 0 && (
                    <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-4 space-y-2">
                      <div className="flex items-center gap-1.5 font-semibold text-ice-100">
                        <FileText className="h-4 w-4 text-cyan-400" /> AI-Generated Draft Reports (Human Review Required)
                      </div>
                      <ul className="divide-y divide-ocean-700/70">
                        {selectedCase.reports.map((r) => (
                          <li key={r.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                            <div>
                              <span className="font-mono text-ice-100">{r.id}</span> · v{r.version} · {r.state}
                            </div>
                            <button
                              type="button"
                              className={secondaryBtn}
                              onClick={() => portalService.downloadReportPdf(r.id, token)}
                            >
                              <Download className="h-3.5 w-3.5" /> Download PDF
                            </button>
                          </li>
                        ))}
                      </ul>
                    </div>
                  )}

                  {/* Remarks, Actions Taken, Request Evidence */}
                  <div className="grid gap-3 md:grid-cols-2">
                    <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                      <div className="flex items-center gap-1.5 font-semibold text-ice-100">
                        <MessageSquare className="h-3.5 w-3.5 text-cyan-400" /> Add Official Remark
                      </div>
                      <textarea
                        className={`${inputCls} min-h-[70px]`}
                        placeholder="Official remark or internal review note…"
                        value={remarkForm.remark}
                        onChange={(e) => setRemarkForm((p) => ({ ...p, remark: e.target.value }))}
                      />
                      <label className="flex items-center gap-2 text-[11px] text-ice-300">
                        <input
                          type="checkbox"
                          className="accent-cyan-400"
                          checked={remarkForm.public_visible}
                          onChange={(e) => setRemarkForm((p) => ({ ...p, public_visible: e.target.checked }))}
                        />
                        Visible on public/researcher timeline (uncheck for internal note)
                      </label>
                      <button
                        type="button"
                        disabled={busy || remarkForm.remark.trim().length < 4}
                        className={secondaryBtn}
                        onClick={() =>
                          runAction(async () => {
                            await governmentService.addRemark(selectedCase.id, remarkForm.remark, remarkForm.public_visible, token);
                            setRemarkForm((p) => ({ ...p, remark: '' }));
                          }, 'Official remark saved.')
                        }
                      >
                        Save remark
                      </button>
                    </div>

                    <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                      <div className="font-semibold text-ice-100">Record Action Taken</div>
                      <select
                        className={inputCls}
                        value={actionForm.action_type}
                        onChange={(e) => setActionForm((p) => ({ ...p, action_type: e.target.value }))}
                      >
                        {['field_inspection', 'containment', 'cleanup', 'enforcement_notice', 'monitoring', 'agency_coordination', 'other'].map((t) => (
                          <option key={t} value={t}>{t.replaceAll('_', ' ')}</option>
                        ))}
                      </select>
                      <textarea
                        className={`${inputCls} min-h-[60px]`}
                        placeholder="Describe action taken (min 8 chars)…"
                        value={actionForm.summary}
                        onChange={(e) => setActionForm((p) => ({ ...p, summary: e.target.value }))}
                      />
                      <label className="flex items-center gap-2 text-[11px] text-ice-300">
                        <input
                          type="checkbox"
                          className="accent-cyan-400"
                          checked={actionForm.advance_status}
                          onChange={(e) => setActionForm((p) => ({ ...p, advance_status: e.target.checked }))}
                        />
                        Advance status to &ldquo;action taken&rdquo; when eligible
                      </label>
                      <button
                        type="button"
                        disabled={busy || actionForm.summary.trim().length < 8}
                        className={primaryBtn}
                        onClick={() =>
                          runAction(async () => {
                            await governmentService.recordAction(selectedCase.id, actionForm, token);
                            setActionForm((p) => ({ ...p, summary: '' }));
                          }, 'Field action recorded and synced to reporter.')
                        }
                      >
                        Record action
                      </button>
                    </div>
                  </div>

                  <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 flex flex-wrap items-center gap-2">
                    <input
                      className={`${inputCls} flex-1 min-w-[220px]`}
                      placeholder="Request additional evidence from reporter (min 8 chars)…"
                      value={evidenceReqMsg}
                      onChange={(e) => setEvidenceReqMsg(e.target.value)}
                    />
                    <button
                      type="button"
                      disabled={busy || evidenceReqMsg.trim().length < 8}
                      className={secondaryBtn}
                      onClick={() =>
                        runAction(async () => {
                          await governmentService.requestAdditionalEvidence(selectedCase.id, evidenceReqMsg, token);
                          setEvidenceReqMsg('');
                        }, 'Evidence request sent to reporter.')
                      }
                    >
                      Request evidence
                    </button>
                  </div>

                  {/* Resolution Report & Assisted Manual Submission Package */}
                  <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3.5 space-y-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <h3 className="font-semibold text-ice-100">Resolution Report & Assisted Submission Package</h3>
                        <p className="text-[11px] text-ice-400">
                          Packages are strictly assisted manual exports — no official portal submission is performed automatically.
                        </p>
                      </div>
                      <div className="flex flex-wrap items-center gap-2">
                        <button
                          type="button"
                          disabled={busy}
                          className={secondaryBtn}
                          onClick={() =>
                            runAction(async () => {
                              const rep = await governmentService.getResolutionReport(selectedCase.id, token);
                              setResolutionReport(rep);
                            }, 'Resolution report generated.')
                          }
                        >
                          <FileText className="h-3.5 w-3.5" /> View resolution report
                        </button>
                      </div>
                    </div>

                    <div className="flex flex-wrap items-center gap-2">
                      <select
                        className={`${inputCls} max-w-[260px]`}
                        value={selectedAdapterId}
                        onChange={(e) => setSelectedAdapterId(e.target.value)}
                      >
                        {(adapters.length > 0
                          ? adapters
                          : [
                              { id: 'cpgrams_manual', name: 'CPGRAMS (Assisted Manual)' },
                              { id: 'cpcb_pwm_manual', name: 'CPCB PWM (Assisted Manual)' },
                              { id: 'state_pcb_manual', name: 'State PCB / PCC (Assisted Manual)' },
                            ]
                        ).map((ad) => (
                          <option key={ad.id} value={ad.id}>
                            {ad.name}
                          </option>
                        ))}
                      </select>
                      <button
                        type="button"
                        disabled={busy}
                        className={secondaryBtn}
                        onClick={() =>
                          runAction(async () => {
                            const pkg = await governmentService.prepareSubmissionPackage(
                              selectedCase.id,
                              selectedAdapterId,
                              token
                            );
                            setSubmissionPkg(pkg);
                          }, 'Assisted manual submission package prepared (NOT submitted externally).')
                        }
                      >
                        Prepare manual package
                      </button>
                      {submissionPkg && (
                        <button
                          type="button"
                          className={secondaryBtn}
                          onClick={() => {
                            const blob = new Blob([JSON.stringify(submissionPkg, null, 2)], {
                              type: 'application/json',
                            });
                            const url = URL.createObjectURL(blob);
                            const a = document.createElement('a');
                            a.href = url;
                            a.download = `assisted-submission-${selectedCase.id}-${selectedAdapterId}.json`;
                            a.click();
                            URL.revokeObjectURL(url);
                          }}
                        >
                          <Download className="h-3.5 w-3.5" /> Download JSON
                        </button>
                      )}
                    </div>

                    {submissionPkg && (
                      <div className="rounded border border-amber-500/35 bg-amber-500/10 p-2.5 text-[11px] text-amber-100">
                        <div className="font-semibold">
                          Official submission performed: {String(submissionPkg.official_submission_performed)} (assisted manual only)
                        </div>
                        <p className="mt-0.5 text-amber-100/90">
                          Portal: <span className="font-mono">{submissionPkg.official_url || submissionPkg.adapter_id}</span>
                        </p>
                      </div>
                    )}

                    {resolutionReport && (
                      <div className="rounded border border-cyan-500/30 bg-ocean-900 p-2.5 text-[11px] text-ice-200 space-y-1">
                        <div className="flex items-center justify-between gap-2">
                          <span className="font-semibold text-cyan-300">
                            Resolution Summary ({resolutionReport.status})
                          </span>
                          <button
                            type="button"
                            className="font-mono text-[10px] text-cyan-300 underline"
                            onClick={() => {
                              const blob = new Blob([JSON.stringify(resolutionReport, null, 2)], {
                                type: 'application/json',
                              });
                              const url = URL.createObjectURL(blob);
                              const a = document.createElement('a');
                              a.href = url;
                              a.download = `resolution-report-${selectedCase.id}.json`;
                              a.click();
                              URL.revokeObjectURL(url);
                            }}
                          >
                            Download JSON
                          </button>
                        </div>
                        <p>
                          Evidence: {resolutionReport.evidence_summary?.verified ?? 0}/{resolutionReport.evidence_summary?.total ?? 0} verified · Actions: {(resolutionReport.actions_taken || []).length} · AI findings disclosed: {resolutionReport.ai_findings_disclosure?.count ?? 0}
                        </p>
                        {resolutionReport.resolution?.resolution_note && (
                          <p className="text-emerald-200">Note: {resolutionReport.resolution.resolution_note}</p>
                        )}
                      </div>
                    )}
                  </div>

                  {/* Full Case Timeline */}
                  <div>
                    <h3 className="font-semibold text-ice-100">Full Case Timeline (Includes Internal Remarks)</h3>
                    <ul className="mt-2 divide-y divide-ocean-700/70">
                      {(selectedCase.history || []).map((h) => (
                        <li key={h.id} className="flex items-start justify-between gap-2 py-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <StatusBadge status={h.status} />
                              {h.public_visible === false && (
                                <span className="rounded border border-amber-500/40 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-200">
                                  internal
                                </span>
                              )}
                              <span className="font-mono text-[10px] text-ice-400">
                                {String(h.actor_role || '').replaceAll('_', ' ')}
                              </span>
                            </div>
                            <p className="mt-1 text-ice-300">{h.comment}</p>
                          </div>
                          <span className="shrink-0 font-mono text-[10px] text-ice-400">
                            {String(h.created_at || '').slice(0, 19).replace('T', ' ')}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                </div>
              )}
            </section>
          </div>
        </div>
      )}

      {/* OFFICERS & JURISDICTION TAB */}
      {tab === 'organization' && canManageOrg && (
        <div className="space-y-5">
          <section className={card}>
            <h2 className="flex items-center gap-2 text-sm font-semibold text-ice-100">
              <Building2 className="h-4 w-4 text-cyan-400" /> Invite Government Officer
            </h2>
            <div className="mt-3 grid gap-3 sm:grid-cols-3">
              <label className={labelCls}>
                <span>Full name</span>
                <input
                  className={inputCls}
                  value={inviteForm.full_name}
                  onChange={(e) => setInviteForm((p) => ({ ...p, full_name: e.target.value }))}
                />
              </label>
              <label className={labelCls}>
                <span>Official email</span>
                <input
                  className={inputCls}
                  type="email"
                  value={inviteForm.email}
                  onChange={(e) => setInviteForm((p) => ({ ...p, email: e.target.value }))}
                />
              </label>
              <label className={labelCls}>
                <span>Role</span>
                <select
                  className={inputCls}
                  value={inviteForm.role}
                  onChange={(e) => setInviteForm((p) => ({ ...p, role: e.target.value }))}
                >
                  <option value="government_officer">Government Officer</option>
                  <option value="field_officer">Field Officer</option>
                  <option value="resolution_verifier">Resolution Verifier</option>
                </select>
              </label>
              <label className={labelCls}>
                <span>State</span>
                <input
                  className={inputCls}
                  value={inviteForm.state}
                  onChange={(e) => setInviteForm((p) => ({ ...p, state: e.target.value }))}
                />
              </label>
              <label className={labelCls}>
                <span>District</span>
                <input
                  className={inputCls}
                  value={inviteForm.district}
                  onChange={(e) => setInviteForm((p) => ({ ...p, district: e.target.value }))}
                />
              </label>
              <div className="flex items-end">
                <button
                  type="button"
                  disabled={busy || !inviteForm.full_name || !inviteForm.email}
                  className={`${primaryBtn} w-full`}
                  onClick={() =>
                    runAction(async () => {
                      await governmentService.inviteOfficer(user.organization_id, inviteForm, token);
                      setInviteForm((p) => ({ ...p, full_name: '', email: '' }));
                      await loadOrgAndAudit();
                    }, 'Officer invitation sent.')
                  }
                >
                  Send invitation
                </button>
              </div>
            </div>

            <div className="mt-5 space-y-2 text-xs">
              <h3 className="font-semibold text-ice-100">Organization Officers ({officers.length})</h3>
              <ul className="divide-y divide-ocean-700/70">
                {officers.map((o) => (
                  <li key={o.user_id} className="space-y-2 py-3">
                    <div className="flex flex-wrap items-center justify-between gap-2">
                      <div>
                        <p className="font-medium text-ice-100">{o.full_name || o.user_id}</p>
                        <p className="text-[11px] text-ice-400">
                          {o.email} · {String(o.role || '').replaceAll('_', ' ')} · {o.account_status} ·{' '}
                          {o.jurisdiction_district || '—'}, {o.jurisdiction_state || '—'}
                        </p>
                      </div>
                      <div className="flex flex-wrap gap-2">
                        {o.account_status === 'pending_invitation' && (
                          <button
                            type="button"
                            className={secondaryBtn}
                            onClick={() =>
                              runAction(
                                () => governmentService.resendOfficerInvite(user.organization_id, o.user_id, token),
                                'Invitation resent.'
                              )
                            }
                          >
                            Resend invite
                          </button>
                        )}
                        {o.user_id !== user.id && o.role !== 'government_admin' && (
                          <button
                            type="button"
                            className={secondaryBtn}
                            onClick={() =>
                              setEditingOfficer({
                                user_id: o.user_id,
                                role: o.role,
                                jurisdiction_state: o.jurisdiction_state || '',
                                jurisdiction_district: o.jurisdiction_district || '',
                              })
                            }
                          >
                            Edit role/scope
                          </button>
                        )}
                        {o.user_id !== user.id && o.role !== 'government_admin' && o.account_status === 'suspended' && (
                          <button
                            type="button"
                            className={primaryBtn}
                            onClick={() =>
                              runAction(async () => {
                                await governmentService.reactivateOfficer(user.organization_id, o.user_id, token);
                                await loadOrgAndAudit();
                              }, 'Officer account reactivated.')
                            }
                          >
                            Reactivate
                          </button>
                        )}
                        {o.user_id !== user.id && o.role !== 'government_admin' && o.account_status !== 'suspended' && (
                          <div className="flex items-center gap-1.5">
                            <input
                              className={`${inputCls} max-w-[160px]`}
                              placeholder="Suspend reason"
                              value={suspendReasons[o.user_id] || ''}
                              onChange={(e) => setSuspendReasons((p) => ({ ...p, [o.user_id]: e.target.value }))}
                            />
                            <button
                              type="button"
                              className={secondaryBtn}
                              onClick={() =>
                                runAction(async () => {
                                  await governmentService.suspendOfficer(
                                    user.organization_id,
                                    o.user_id,
                                    suspendReasons[o.user_id] || 'Suspended by organization admin',
                                    token
                                  );
                                  await loadOrgAndAudit();
                                }, 'Officer suspended and sessions revoked.')
                              }
                            >
                              Suspend
                            </button>
                          </div>
                        )}
                      </div>
                    </div>

                    {editingOfficer?.user_id === o.user_id && (
                      <div className="flex flex-wrap items-center gap-2 rounded-lg border border-ocean-700 bg-ocean-950/70 p-2.5">
                        <select
                          className={`${inputCls} max-w-[180px]`}
                          value={editingOfficer.role}
                          onChange={(e) => setEditingOfficer((p) => ({ ...p, role: e.target.value }))}
                        >
                          <option value="government_officer">Government Officer</option>
                          <option value="field_officer">Field Officer</option>
                          <option value="resolution_verifier">Resolution Verifier</option>
                        </select>
                        <input
                          className={`${inputCls} max-w-[150px]`}
                          placeholder="State"
                          value={editingOfficer.jurisdiction_state}
                          onChange={(e) => setEditingOfficer((p) => ({ ...p, jurisdiction_state: e.target.value }))}
                        />
                        <input
                          className={`${inputCls} max-w-[150px]`}
                          placeholder="District"
                          value={editingOfficer.jurisdiction_district}
                          onChange={(e) => setEditingOfficer((p) => ({ ...p, jurisdiction_district: e.target.value }))}
                        />
                        <button
                          type="button"
                          className={primaryBtn}
                          onClick={() =>
                            runAction(async () => {
                              await governmentService.updateOfficer(
                                user.organization_id,
                                editingOfficer.user_id,
                                {
                                  role: editingOfficer.role,
                                  state: editingOfficer.jurisdiction_state,
                                  district: editingOfficer.jurisdiction_district,
                                },
                                token
                              );
                              setEditingOfficer(null);
                              await loadOrgAndAudit();
                            }, 'Officer role & jurisdiction updated.')
                          }
                        >
                          Save
                        </button>
                        <button type="button" className={secondaryBtn} onClick={() => setEditingOfficer(null)}>
                          Cancel
                        </button>
                      </div>
                    )}
                  </li>
                ))}
              </ul>
            </div>
          </section>

          <section className={card}>
            <h2 className="text-sm font-semibold text-ice-100">Organization GeoJSON Jurisdiction Boundary</h2>
            <p className="mt-1 text-xs text-ice-400">
              Supply a valid WGS84 GeoJSON <span className="font-mono">Polygon</span> or <span className="font-mono">MultiPolygon</span> (closed rings, [lon, lat]).
              Submissions by organization admins remain unverified until a platform administrator confirms the boundary.
            </p>
            <div className="mt-3 space-y-3">
              <label className={labelCls}>
                <span>Source note</span>
                <input
                  className={inputCls}
                  placeholder="Reference document or official coastal boundary source"
                  value={jurisdictionNote}
                  onChange={(e) => setJurisdictionNote(e.target.value)}
                />
              </label>
              <label className={labelCls}>
                <span>GeoJSON Geometry</span>
                <textarea
                  className={`${inputCls} min-h-[160px] font-mono text-[11px]`}
                  placeholder='{"type":"Polygon","coordinates":[[[73.7,15.3],[74.0,15.3],[74.0,15.6],[73.7,15.6],[73.7,15.3]]]}'
                  value={jurisdictionText}
                  onChange={(e) => setJurisdictionText(e.target.value)}
                />
              </label>
              <button
                type="button"
                disabled={busy || !jurisdictionText.trim()}
                className={primaryBtn}
                onClick={() =>
                  runAction(async () => {
                    let parsed;
                    try {
                      parsed = JSON.parse(jurisdictionText);
                    } catch {
                      throw new Error('Invalid JSON syntax for GeoJSON jurisdiction.');
                    }
                    await governmentService.setOrganizationJurisdiction(
                      user.organization_id,
                      {
                        type: parsed?.type,
                        coordinates: parsed?.coordinates,
                        source_note: jurisdictionNote || undefined,
                      },
                      token
                    );
                  }, 'Jurisdiction boundary saved (pending platform admin verification).')
                }
              >
                Save GeoJSON boundary
              </button>
            </div>
          </section>
        </div>
      )}

      {/* AUDIT LOG TAB */}
      {tab === 'audit' && canViewAudit && (
        <section className={card}>
          <h2 className="text-sm font-semibold text-ice-100">
            {isPlatformAdmin ? 'Platform Audit Log' : 'Organization Audit Log'} ({auditLogs.length})
          </h2>
          {auditLogs.length === 0 ? (
            <p className="mt-3 text-xs text-ice-400">No audit entries recorded yet.</p>
          ) : (
            <ul className="mt-3 divide-y divide-ocean-700/70 font-mono text-[11px] text-ice-300">
              {auditLogs.map((entry) => (
                <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                  <span>
                    <span className="text-cyan-300">{entry.action}</span>
                    {entry.target_id ? ` · target=${entry.target_id}` : ''}
                    {entry.status ? ` · status=${entry.status}` : ''}
                  </span>
                  <span className="text-ice-400">{String(entry.created_at || '').slice(0, 19).replace('T', ' ')}</span>
                </li>
              ))}
            </ul>
          )}
        </section>
      )}
    </div>
  );
}

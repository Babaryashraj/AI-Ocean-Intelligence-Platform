import { useCallback, useEffect, useMemo, useState } from 'react';
import {
  AlertCircle,
  Bell,
  CheckCircle2,
  Cpu,
  Download,
  FileText,
  History,
  LayoutDashboard,
  LogOut,
  MapPin,
  PlusCircle,
  RefreshCw,
  Send,
  Upload,
} from 'lucide-react';
import { useNavigate } from 'react-router-dom';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { portalService } from '../services/portalService.js';
import { PortalLocationPicker } from '../components/map/PortalLocationPicker.jsx';

const card = 'rounded-xl border border-ocean-700 bg-ocean-900/85 p-5 sm:p-6';
const inputCls =
  'w-full rounded-lg border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100 placeholder:text-ice-400/70 focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400';
const labelCls = 'grid gap-1.5 text-xs font-medium text-ice-200';
const primaryBtn =
  'inline-flex items-center justify-center gap-1.5 rounded-lg bg-cyan-500 px-3.5 py-2 text-xs font-semibold text-ocean-950 transition-colors hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60';
const secondaryBtn =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-ocean-600 bg-ocean-850 px-3 py-1.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/50 hover:text-cyan-300 disabled:cursor-not-allowed disabled:opacity-60';

const LIFECYCLE_STEPS = [
  'draft',
  'submitted',
  'under_review',
  'acknowledged',
  'assigned',
  'investigation',
  'action_taken',
  'resolved',
];

function StatusPill({ status }) {
  const s = (status || 'draft').toLowerCase();
  const styles = {
    draft: 'border-slate-500/40 bg-slate-500/15 text-slate-200',
    submitted: 'border-cyan-500/40 bg-cyan-500/10 text-cyan-300',
    under_review: 'border-amber-500/40 bg-amber-500/10 text-amber-300',
    acknowledged: 'border-sky-500/40 bg-sky-500/10 text-sky-300',
    assigned: 'border-indigo-500/40 bg-indigo-500/10 text-indigo-300',
    investigation: 'border-orange-500/40 bg-orange-500/10 text-orange-300',
    action_taken: 'border-teal-500/40 bg-teal-500/10 text-teal-300',
    resolved: 'border-emerald-500/40 bg-emerald-500/10 text-emerald-300',
    rejected: 'border-red-500/40 bg-red-500/10 text-red-300',
  };
  return (
    <span className={`inline-flex rounded border px-2 py-0.5 font-mono text-[10px] uppercase ${styles[s] || styles.draft}`}>
      {s.replaceAll('_', ' ')}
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
        isErr
          ? 'border-red-500/40 bg-red-500/10 text-red-200'
          : 'border-teal-500/40 bg-teal-500/10 text-teal-200'
      }`}
    >
      {isErr ? <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" /> : <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" />}
      <span>{feedback.message}</span>
    </div>
  );
}

export default function PublicResearcherPortalPage({ initialTab = 'dashboard' }) {
  const { user, session, logout, request, refreshUser } = useIdentity();
  const navigate = useNavigate();
  const token = session?.access_token;

  const [tab, setTab] = useState(initialTab);
  const [dashboard, setDashboard] = useState(null);
  const [categories, setCategories] = useState([]);
  const [incidents, setIncidents] = useState([]);
  const [selectedIncident, setSelectedIncident] = useState(null);
  const [reports, setReports] = useState([]);
  const [selectedReport, setSelectedReport] = useState(null);
  const [reportVersions, setReportVersions] = useState([]);
  const [notifications, setNotifications] = useState([]);
  const [unreadCount, setUnreadCount] = useState(0);
  const [feedback, setFeedback] = useState({ kind: '', message: '' });
  const [busy, setBusy] = useState(false);

  // Submit form state
  const [form, setForm] = useState({
    title: '',
    description: '',
    category: 'marine_debris',
    observed_at: '',
    latitude: '',
    longitude: '',
    state: user?.state || '',
    district: user?.district || '',
    visibility: 'restricted',
    submit_immediately: true,
  });
  const [authorityLookup, setAuthorityLookup] = useState(null);
  const [uploadFile, setUploadFile] = useState(null);
  const [uploadModule, setUploadModule] = useState('');
  const [editSummary, setEditSummary] = useState('');
  const [editNote, setEditNote] = useState('');
  const [profileForm, setProfileForm] = useState({
    country: user?.country || '',
    state: user?.state || '',
    district: user?.district || '',
    preferred_language: user?.preferred_language || 'en',
  });

  const activeCategory = useMemo(
    () => categories.find((c) => c.id === form.category) || null,
    [categories, form.category]
  );

  const loadAll = useCallback(async () => {
    if (!token) return;
    try {
      const [dashRes, catRes, incRes, repRes, notifRes] = await Promise.all([
        portalService.getDashboard(token),
        portalService.getCategories(token),
        portalService.listIncidents(token),
        portalService.listReports(token),
        portalService.listNotifications(token),
      ]);
      setDashboard(dashRes);
      setCategories(catRes.categories || []);
      setIncidents(incRes.incidents || []);
      setReports(repRes.reports || []);
      setNotifications(notifRes.notifications || []);
      setUnreadCount(notifRes.unread_count || 0);
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  }, [token]);

  useEffect(() => {
    loadAll();
  }, [loadAll]);

  const openIncident = async (id) => {
    setFeedback({ kind: '', message: '' });
    try {
      const detail = await portalService.getIncident(id, token);
      setSelectedIncident(detail);
      setUploadModule(detail.category && categories.find((c) => c.id === detail.category)?.evidence_module || '');
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const openReport = async (id) => {
    setFeedback({ kind: '', message: '' });
    try {
      const [doc, vers] = await Promise.all([
        portalService.getReport(id, token),
        portalService.getReportVersions(id, token),
      ]);
      setSelectedReport(doc);
      setReportVersions(vers.versions || []);
      setEditSummary(doc.report?.executive_summary || '');
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const handleLookup = async () => {
    if (form.latitude === '' || form.longitude === '') {
      setFeedback({ kind: 'error', message: 'Enter or click latitude and longitude on the map first.' });
      return;
    }
    setFeedback({ kind: '', message: '' });
    try {
      const res = await portalService.lookupLocation(
        {
          latitude: form.latitude,
          longitude: form.longitude,
          category: form.category,
          state: form.state,
          district: form.district,
        },
        token
      );
      setAuthorityLookup(res);
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const handleCreateIncident = async (e) => {
    e.preventDefault();
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      const hasCoords = form.latitude !== '' && form.longitude !== '';
      const payload = {
        title: form.title,
        description: form.description,
        category: form.category,
        observed_at: form.observed_at ? new Date(form.observed_at).toISOString() : null,
        submit_immediately: form.submit_immediately,
        location: hasCoords
          ? {
              latitude: Number(form.latitude),
              longitude: Number(form.longitude),
              crs: 'EPSG:4326',
              location_source: 'user_selected',
              state: form.state.trim() || null,
              district: form.district.trim() || null,
              visibility: form.visibility,
            }
          : null,
      };
      const created = await portalService.createIncident(payload, token);
      setFeedback({
        kind: 'success',
        message: `Incident created (${created.state}). You can now upload evidence and run AI analysis.`,
      });
      setForm((p) => ({ ...p, title: '', description: '', observed_at: '' }));
      await loadAll();
      await openIncident(created.id);
      setTab('incidents');
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleUpload = async () => {
    if (!selectedIncident || !uploadFile) return;
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      await portalService.uploadAttachment(selectedIncident.id, uploadFile, uploadModule || null, token);
      setUploadFile(null);
      setFeedback({ kind: 'success', message: 'Evidence uploaded and integrity-checked (SHA-256).' });
      await openIncident(selectedIncident.id);
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleAnalyze = async (att) => {
    if (!selectedIncident) return;
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      await portalService.analyzeAttachment(
        selectedIncident.id,
        att.id,
        uploadModule || att.requested_module || undefined,
        token
      );
      setFeedback({ kind: 'success', message: 'AI model inference completed and saved as unverified evidence.' });
      await openIncident(selectedIncident.id);
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const handleGenerateReport = async () => {
    if (!selectedIncident) return;
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      const doc = await portalService.generateReport(selectedIncident.id, token);
      setFeedback({ kind: 'success', message: `Gemini draft report generated (${doc.id}). Human review required.` });
      await loadAll();
      await openReport(doc.id);
      setTab('reports');
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const tabs = [
    { id: 'dashboard', label: 'Dashboard', icon: LayoutDashboard },
    { id: 'submit', label: 'Submit Incident', icon: PlusCircle },
    { id: 'incidents', label: `My Incidents (${incidents.length})`, icon: MapPin },
    { id: 'reports', label: `My Reports (${reports.length})`, icon: FileText },
    { id: 'notifications', label: `Notifications${unreadCount ? ` (${unreadCount})` : ''}`, icon: Bell },
  ];

  const stats = dashboard?.summary || {};
  const selectedCoords =
    form.latitude !== '' && form.longitude !== ''
      ? { latitude: Number(form.latitude), longitude: Number(form.longitude) }
      : null;

  return (
    <div className="mx-auto max-w-6xl space-y-5">
      {/* Header */}
      <section className={card}>
        <div className="flex flex-wrap items-center justify-between gap-4">
          <div>
            <p className="font-mono text-[11px] tracking-wider text-cyan-400 uppercase">
              {(user?.role || 'public_user').replaceAll('_', ' ')} portal
            </p>
            <h1 className="mt-0.5 text-2xl font-semibold text-ice-100">
              Welcome, {user?.full_name}
            </h1>
            <p className="mt-1 text-xs text-ice-300">
              {user?.email}
              {dashboard?.profile?.researcher_profile
                ? ` · ${dashboard.profile.researcher_profile.institution} (affiliation: ${dashboard.profile.researcher_profile.verification_status})`
                : ''}
            </p>
          </div>
          <div className="flex items-center gap-2">
            <button type="button" className={secondaryBtn} onClick={loadAll}>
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

        {/* Navigation tabs */}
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

      {/* TAB 1: DASHBOARD */}
      {tab === 'dashboard' && (
        <div className="space-y-5">
          <div className="grid gap-3 sm:grid-cols-2 lg:grid-cols-5">
            {[
              ['Submitted Incidents', stats.total_submitted_incidents ?? 0, 'text-cyan-300'],
              ['Under Review', stats.under_review ?? 0, 'text-amber-300'],
              ['Acknowledged', stats.acknowledged ?? 0, 'text-sky-300'],
              ['In Progress', stats.investigations_in_progress ?? 0, 'text-indigo-300'],
              ['Resolved', stats.resolved ?? 0, 'text-emerald-300'],
            ].map(([label, val, color]) => (
              <div key={label} className="rounded-xl border border-ocean-700 bg-ocean-900/85 p-4">
                <div className="text-[11px] font-medium text-ice-400">{label}</div>
                <div className={`mt-1 font-mono text-2xl font-semibold tabular-nums ${color}`}>{val}</div>
              </div>
            ))}
          </div>

          <div className="grid gap-5 lg:grid-cols-2">
            <section className={card}>
              <h2 className="text-sm font-semibold text-ice-100">Your Mapped Incidents</h2>
              <div className="mt-3">
                <PortalLocationPicker incidents={incidents} heightClass="h-[260px]" />
              </div>
            </section>

            <section className={card}>
              <h2 className="flex items-center gap-2 text-sm font-semibold text-ice-100">
                <History className="h-4 w-4 text-cyan-400" /> Recent Activity
              </h2>
              {(dashboard?.recent_activity || []).length === 0 ? (
                <p className="mt-3 text-xs text-ice-400">No incident activity yet. Submit your first observation.</p>
              ) : (
                <ul className="mt-3 divide-y divide-ocean-700/70 text-xs">
                  {dashboard.recent_activity.map((ev) => (
                    <li key={ev.id} className="flex items-start justify-between gap-2 py-2.5">
                      <div>
                        <StatusPill status={ev.status} />
                        <p className="mt-1 text-ice-200">{ev.comment || 'Status updated'}</p>
                      </div>
                      <span className="shrink-0 font-mono text-[10px] text-ice-400">
                        {String(ev.created_at || '').slice(0, 16).replace('T', ' ')}
                      </span>
                    </li>
                  ))}
                </ul>
              )}
            </section>
          </div>
        </div>
      )}

      {/* TAB 2: SUBMIT INCIDENT */}
      {tab === 'submit' && (
        <section className={card}>
          <h2 className="text-lg font-semibold text-ice-100">Submit Environmental Incident</h2>
          <p className="mt-1 text-xs text-ice-400">
            Select coordinates on the map (EPSG:4326) or enter them manually. AI evidence analysis is available after creating the incident.
          </p>
          <form className="mt-5 grid gap-4" onSubmit={handleCreateIncident}>
            <div className="grid gap-4 sm:grid-cols-2">
              <label className={labelCls}>
                <span>Incident Title *</span>
                <input
                  className={inputCls}
                  required
                  minLength={3}
                  value={form.title}
                  onChange={(e) => setForm((p) => ({ ...p, title: e.target.value }))}
                  placeholder="e.g., Shoreline plastic accumulation near Panaji"
                />
              </label>
              <label className={labelCls}>
                <span>Category *</span>
                <select
                  className={inputCls}
                  value={form.category}
                  onChange={(e) => setForm((p) => ({ ...p, category: e.target.value }))}
                >
                  {categories.map((c) => (
                    <option key={c.id} value={c.id}>{c.label}</option>
                  ))}
                </select>
              </label>
            </div>

            {activeCategory && (
              <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 text-xs text-ice-300">
                <div className="font-medium text-cyan-300">
                  {activeCategory.model_supported
                    ? `AI Model Available: ${activeCategory.model_label}`
                    : 'No automated image classifier bundled for this category (manual review)'}
                </div>
                <div className="mt-0.5 text-ice-400">Accepted: {activeCategory.accepted_inputs}</div>
                <div className="mt-0.5 text-amber-200/90">Limitation: {activeCategory.limitations}</div>
              </div>
            )}

            <label className={labelCls}>
              <span>Description *</span>
              <textarea
                className={`${inputCls} min-h-[92px]`}
                required
                minLength={10}
                value={form.description}
                onChange={(e) => setForm((p) => ({ ...p, description: e.target.value }))}
                placeholder="Describe what was observed, approximate extent, sea conditions, and source context."
              />
            </label>

            <div className="grid gap-4 sm:grid-cols-3">
              <label className={labelCls}>
                <span>Observation Date &amp; Time</span>
                <input
                  className={inputCls}
                  type="datetime-local"
                  value={form.observed_at}
                  onChange={(e) => setForm((p) => ({ ...p, observed_at: e.target.value }))}
                />
              </label>
              <label className={labelCls}>
                <span>State / UT (unverified)</span>
                <input
                  className={inputCls}
                  value={form.state}
                  onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
                />
              </label>
              <label className={labelCls}>
                <span>District (unverified)</span>
                <input
                  className={inputCls}
                  value={form.district}
                  onChange={(e) => setForm((p) => ({ ...p, district: e.target.value }))}
                />
              </label>
            </div>

            <div className="space-y-2">
              <PortalLocationPicker
                selected={selectedCoords}
                onSelect={(pt) =>
                  setForm((p) => ({
                    ...p,
                    latitude: String(pt.latitude),
                    longitude: String(pt.longitude),
                  }))
                }
                heightClass="h-[260px]"
              />
              <div className="grid gap-3 sm:grid-cols-4">
                <label className={labelCls}>
                  <span>Latitude (-90 to 90)</span>
                  <input
                    className={inputCls}
                    type="number"
                    step="any"
                    min="-90"
                    max="90"
                    value={form.latitude}
                    onChange={(e) => setForm((p) => ({ ...p, latitude: e.target.value }))}
                  />
                </label>
                <label className={labelCls}>
                  <span>Longitude (-180 to 180)</span>
                  <input
                    className={inputCls}
                    type="number"
                    step="any"
                    min="-180"
                    max="180"
                    value={form.longitude}
                    onChange={(e) => setForm((p) => ({ ...p, longitude: e.target.value }))}
                  />
                </label>
                <label className={labelCls}>
                  <span>Location Visibility</span>
                  <select
                    className={inputCls}
                    value={form.visibility}
                    onChange={(e) => setForm((p) => ({ ...p, visibility: e.target.value }))}
                  >
                    <option value="restricted">Restricted (private)</option>
                    <option value="public">Public map opt-in</option>
                  </select>
                </label>
                <div className="flex items-end">
                  <button type="button" className={`${secondaryBtn} h-[38px] w-full`} onClick={handleLookup}>
                    <MapPin className="h-3.5 w-3.5" /> Suggest authorities
                  </button>
                </div>
              </div>
            </div>

            {authorityLookup && (
              <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 text-xs space-y-2">
                <div className="flex flex-wrap items-center justify-between gap-2">
                  <span className="font-medium text-ice-100">
                    Authority Suggestions (manual verification required)
                  </span>
                  {authorityLookup.jurisdiction?.status && (
                    <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] text-cyan-200">
                      {authorityLookup.jurisdiction.status.replaceAll('_', ' ')}
                    </span>
                  )}
                </div>
                <p className="text-[11px] text-amber-200">{authorityLookup.jurisdiction?.note}</p>
                {(authorityLookup.jurisdiction?.matched_organizations || []).length > 0 && (
                  <div className="rounded border border-teal-500/30 bg-teal-500/5 p-2">
                    <div className="text-[11px] font-medium text-teal-200">Matched Verified Pilot Organizations</div>
                    <ul className="mt-1 space-y-0.5 text-[11px] text-ice-200">
                      {authorityLookup.jurisdiction.matched_organizations.map((org) => (
                        <li key={org.id || org.organization_id}>
                          {org.department_name} ({org.district}, {org.state}) ·{' '}
                          <span className="font-mono text-[10px] text-teal-300">
                            {org.match_method || (org.jurisdiction_verified ? 'geojson_polygon' : 'metadata')}
                          </span>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}
                <ul className="space-y-1">
                  {(authorityLookup.authority_suggestions || []).map((a) => (
                    <li key={a.id}>
                      <a className="text-cyan-300 hover:underline" href={a.url} target="_blank" rel="noreferrer">
                        {a.name}
                      </a>{' '}
                      <span className="text-ice-400">({a.submission_mode})</span>
                    </li>
                  ))}
                </ul>
              </div>
            )}

            <label className="flex items-center gap-2 text-xs text-ice-200">
              <input
                type="checkbox"
                checked={form.submit_immediately}
                onChange={(e) => setForm((p) => ({ ...p, submit_immediately: e.target.checked }))}
                className="accent-cyan-400"
              />
              Submit immediately for review (uncheck to save as draft)
            </label>

            <div>
              <button type="submit" disabled={busy} className={primaryBtn}>
                <Send className="h-3.5 w-3.5" /> {busy ? 'Saving…' : form.submit_immediately ? 'Create & Submit Incident' : 'Save Draft'}
              </button>
            </div>
          </form>
        </section>
      )}

      {/* TAB 3: MY INCIDENTS */}
      {tab === 'incidents' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <section className={`${card} lg:col-span-5`}>
            <h2 className="text-sm font-semibold text-ice-100">My Incidents ({incidents.length})</h2>
            {incidents.length === 0 ? (
              <p className="mt-3 text-xs text-ice-400">No incidents yet.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {incidents.map((inc) => (
                  <li key={inc.id}>
                    <button
                      type="button"
                      onClick={() => openIncident(inc.id)}
                      className={`w-full rounded-lg border p-3 text-left text-xs transition-colors ${
                        selectedIncident?.id === inc.id
                          ? 'border-cyan-400/60 bg-cyan-500/10'
                          : 'border-ocean-700 bg-ocean-950/60 hover:border-ocean-500'
                      }`}
                    >
                      <div className="flex items-center justify-between gap-2">
                        <span className="font-semibold text-ice-100">{inc.title}</span>
                        <StatusPill status={inc.state} />
                      </div>
                      <div className="mt-1 text-[11px] text-ice-400">
                        {inc.category_label || inc.category} · Evidence: {inc.evidence_count || 0}
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={`${card} lg:col-span-7`}>
            {!selectedIncident ? (
              <p className="text-xs text-ice-400">Select an incident to inspect lifecycle progress, upload evidence, run AI analysis, or generate a Gemini report.</p>
            ) : (
              <div className="space-y-5 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-ice-100">{selectedIncident.title}</h2>
                    <p className="text-ice-400">{selectedIncident.category_label || selectedIncident.category} · ID: <span className="font-mono">{selectedIncident.id}</span></p>
                  </div>
                  <div className="flex items-center gap-2">
                    <StatusPill status={selectedIncident.state} />
                    {selectedIncident.state === 'draft' && (
                      <button
                        type="button"
                        disabled={busy}
                        className={primaryBtn}
                        onClick={async () => {
                          setBusy(true);
                          try {
                            await portalService.submitIncident(selectedIncident.id, token);
                            await loadAll();
                            await openIncident(selectedIncident.id);
                            setFeedback({ kind: 'success', message: 'Incident submitted for review.' });
                          } catch (err) {
                            setFeedback({ kind: 'error', message: err.message });
                          } finally {
                            setBusy(false);
                          }
                        }}
                      >
                        Submit draft
                      </button>
                    )}
                  </div>
                </div>

                {/* Lifecycle stepper */}
                <div className="flex flex-wrap gap-1.5">
                  {LIFECYCLE_STEPS.map((step) => {
                    const idx = LIFECYCLE_STEPS.indexOf(selectedIncident.state);
                    const stepIdx = LIFECYCLE_STEPS.indexOf(step);
                    const reached = idx >= stepIdx && idx !== -1;
                    return (
                      <span
                        key={step}
                        className={`rounded px-2 py-0.5 font-mono text-[10px] ${
                          reached ? 'bg-cyan-500/20 text-cyan-200 border border-cyan-500/40' : 'bg-ocean-950 text-ice-400 border border-ocean-700'
                        }`}
                      >
                        {step.replaceAll('_', ' ')}
                      </span>
                    );
                  })}
                </div>

                <p className="text-ice-200">{selectedIncident.description}</p>

                {/* Synchronized Government Routing & Resolution Summary */}
                <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-3 space-y-2">
                  <div className="flex flex-wrap items-center justify-between gap-2">
                    <span className="font-semibold text-ice-100">Authority Routing &amp; Tracking</span>
                    <div className="flex flex-wrap gap-1.5">
                      {selectedIncident.priority && (
                        <span className="rounded border border-amber-500/40 bg-amber-500/10 px-2 py-0.5 font-mono text-[10px] text-amber-200 uppercase">
                          priority: {selectedIncident.priority}
                        </span>
                      )}
                      {selectedIncident.routing_status && (
                        <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 font-mono text-[10px] text-cyan-200">
                          {selectedIncident.routing_status.replaceAll('_', ' ')}
                        </span>
                      )}
                    </div>
                  </div>
                  <div className="grid gap-2 sm:grid-cols-2 text-[11px] text-ice-300">
                    <div>
                      <span className="text-ice-400">Assigned organization: </span>
                      <span className="text-ice-100">
                        {selectedIncident.assigned_organization_name || 'Pending manual routing'}
                      </span>
                      {selectedIncident.routing_method && (
                        <span className="ml-1 font-mono text-[10px] text-ice-400">
                          ({selectedIncident.routing_method.replaceAll('_', ' ')})
                        </span>
                      )}
                    </div>
                    <div>
                      <span className="text-ice-400">Officer status: </span>
                      <span className="text-ice-100">
                        {selectedIncident.assigned_officer_name || (selectedIncident.assigned_user_id ? 'Officer assigned' : 'Unassigned')}
                      </span>
                    </div>
                  </div>
                  {selectedIncident.state === 'resolved' && selectedIncident.resolution_note && (
                    <div className="rounded border border-emerald-500/40 bg-emerald-500/10 p-2 text-[11px] text-emerald-200">
                      <span className="font-semibold">Resolution summary: </span>
                      {selectedIncident.resolution_note}
                    </div>
                  )}
                  {selectedIncident.state === 'rejected' && selectedIncident.rejection_reason && (
                    <div className="rounded border border-red-500/40 bg-red-500/10 p-2 text-[11px] text-red-200">
                      <span className="font-semibold">Rejection reason: </span>
                      {selectedIncident.rejection_reason}
                    </div>
                  )}
                </div>

                {/* Upload & AI inference */}
                <div className="rounded-lg border border-ocean-700 bg-ocean-950/70 p-4 space-y-3">
                  <div className="flex items-center gap-2 font-semibold text-ice-100">
                    <Upload className="h-4 w-4 text-cyan-400" /> Evidence Attachments &amp; AI Analysis
                  </div>
                  <div className="flex flex-wrap items-center gap-2">
                    <input
                      type="file"
                      accept=".jpg,.jpeg,.png,.webp,.tif,.tiff"
                      onChange={(e) => setUploadFile(e.target.files?.[0] || null)}
                      className="text-xs text-ice-300"
                    />
                    <select
                      className={`${inputCls} max-w-[180px]`}
                      value={uploadModule}
                      onChange={(e) => setUploadModule(e.target.value)}
                    >
                      <option value="">Auto / none</option>
                      <option value="marine_debris">Marine Debris YOLOv8x</option>
                      <option value="oil_spill">Oil Spill U-Net++</option>
                      <option value="hab">HAB ResNet18</option>
                      <option value="coral_reef">Coral Reef SegFormer</option>
                      <option value="coral_bleaching">Coral Bleaching BioCLIP</option>
                      <option value="marine_animals">Marine Animals YOLO11x</option>
                    </select>
                    <button type="button" disabled={busy || !uploadFile} className={primaryBtn} onClick={handleUpload}>
                      Upload file
                    </button>
                  </div>

                  {(selectedIncident.attachments || []).length > 0 && (
                    <ul className="divide-y divide-ocean-700/70">
                      {selectedIncident.attachments.map((att) => (
                        <li key={att.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                          <div>
                            <div className="flex flex-wrap items-center gap-1.5">
                              <span className="font-medium text-ice-100">{att.original_filename_sanitized}</span>
                              {att.evidence_role && att.evidence_role !== 'reporter_evidence' && (
                                <span className="rounded border border-sky-500/40 bg-sky-500/10 px-1.5 py-0.5 font-mono text-[10px] text-sky-200">
                                  {att.evidence_role.replaceAll('_', ' ')}
                                </span>
                              )}
                              {att.verification_status && (
                                <span
                                  className={`rounded border px-1.5 py-0.5 font-mono text-[10px] ${
                                    att.verification_status === 'verified'
                                      ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
                                      : att.verification_status === 'rejected'
                                      ? 'border-red-500/40 bg-red-500/10 text-red-200'
                                      : 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                                  }`}
                                >
                                  {att.verification_status.replaceAll('_', ' ')}
                                </span>
                              )}
                            </div>
                            {att.caption && <div className="mt-0.5 text-[11px] text-ice-200">{att.caption}</div>}
                            {att.verification_note && (
                              <div className="mt-0.5 text-[10px] text-ice-300">Review note: {att.verification_note}</div>
                            )}
                            <div className="font-mono text-[10px] text-ice-400">
                              {att.mime_type} · {Math.round(att.size_bytes / 1024)} KB · sha256:{att.sha256.slice(0, 12)}…
                              {att.metadata?.width && att.metadata?.height ? ` · ${att.metadata.width}×${att.metadata.height}` : ''}
                              {att.metadata?.band_count ? ` · ${att.metadata.band_count} bands` : ''}
                              {att.metadata?.crs ? ` · ${att.metadata.crs}` : ''}
                            </div>
                            {(att.metadata?.exif_datetime || att.metadata?.camera_make || att.metadata?.camera_model || att.metadata?.exif_gps) && (
                              <div className="mt-1 space-y-0.5 text-[10px] text-ice-300">
                                {(att.metadata.exif_datetime || att.metadata.camera_make || att.metadata.camera_model) && (
                                  <div className="font-mono text-ice-300">
                                    EXIF: {[att.metadata.exif_datetime, [att.metadata.camera_make, att.metadata.camera_model].filter(Boolean).join(' ')].filter(Boolean).join(' · ')}
                                  </div>
                                )}
                                {att.metadata.exif_gps && (
                                  <div className="rounded border border-amber-500/35 bg-amber-500/10 px-1.5 py-0.5 font-mono text-[10px] text-amber-200 inline-block">
                                    EXIF GPS (UNVERIFIED — not auto-trusted): {att.metadata.exif_gps.latitude}, {att.metadata.exif_gps.longitude} ({att.metadata.exif_gps.crs})
                                  </div>
                                )}
                              </div>
                            )}
                          </div>
                          <div className="flex gap-2">
                            <button type="button" className={secondaryBtn} onClick={() => portalService.downloadAttachment(att.id, att.original_filename_sanitized, token)}>
                              <Download className="h-3.5 w-3.5" /> Download
                            </button>
                            <button type="button" disabled={busy} className={secondaryBtn} onClick={() => handleAnalyze(att)}>
                              <Cpu className="h-3.5 w-3.5" /> Run AI Analysis
                            </button>
                          </div>
                        </li>
                      ))}
                    </ul>
                  )}
                </div>

                {/* Saved AI findings */}
                {(selectedIncident.evidence || []).length > 0 && (
                  <div className="space-y-2">
                    <h3 className="font-semibold text-ice-100">AI Model Findings (Unverified Predictions)</h3>
                    {selectedIncident.evidence.map((ev) => (
                      <div key={ev.id} className="rounded-lg border border-amber-500/30 bg-amber-500/5 p-3">
                        <div className="flex justify-between font-medium text-amber-200">
                          <span>{ev.model_name || ev.module} ({ev.checkpoint || 'n/a'})</span>
                          <span className="font-mono text-[10px]">{ev.inference_time_ms ?? '—'} ms</span>
                        </div>
                        <pre className="mt-1 overflow-x-auto text-[10px] text-ice-200">
                          {JSON.stringify(ev.prediction, null, 2)}
                        </pre>
                        <div className="mt-1 text-[10px] text-ice-400">
                          Status: {ev.validation_status} · {(ev.known_limitations || [])[0]}
                        </div>
                      </div>
                    ))}
                  </div>
                )}

                <div className="flex flex-wrap gap-2">
                  <button type="button" disabled={busy} className={primaryBtn} onClick={handleGenerateReport}>
                    <FileText className="h-3.5 w-3.5" /> {busy ? 'Generating…' : 'Generate Gemini Report'}
                  </button>
                </div>

                {/* Official public remarks */}
                {(selectedIncident.official_remarks || []).length > 0 && (
                  <div className="space-y-2">
                    <h3 className="font-semibold text-ice-100">Official Public Remarks</h3>
                    <ul className="space-y-2">
                      {selectedIncident.official_remarks.map((rm) => (
                        <li key={rm.id} className="rounded-lg border border-cyan-500/30 bg-cyan-500/5 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-ice-400">
                            <span className="font-medium text-cyan-200">
                              {rm.actor_name || 'Authorized reviewer'} ({String(rm.actor_role || '').replaceAll('_', ' ')})
                            </span>
                            <span className="font-mono">{String(rm.created_at || '').slice(0, 19).replace('T', ' ')}</span>
                          </div>
                          <p className="mt-1 text-ice-200">{rm.remark}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Recorded government actions taken */}
                {(selectedIncident.actions_taken || []).length > 0 && (
                  <div className="space-y-2">
                    <h3 className="font-semibold text-ice-100">Recorded Field &amp; Response Actions</h3>
                    <ul className="space-y-2">
                      {selectedIncident.actions_taken.map((act) => (
                        <li key={act.id} className="rounded-lg border border-teal-500/30 bg-teal-500/5 p-3">
                          <div className="flex flex-wrap items-center justify-between gap-2 text-[10px] text-ice-400">
                            <span className="font-medium text-teal-200 uppercase">
                              {String(act.action_type || 'action').replaceAll('_', ' ')}
                            </span>
                            <span className="font-mono">{String(act.performed_at || act.created_at || '').slice(0, 19).replace('T', ' ')}</span>
                          </div>
                          <p className="mt-1 text-ice-200">{act.summary}</p>
                        </li>
                      ))}
                    </ul>
                  </div>
                )}

                {/* Status timeline */}
                <div>
                  <h3 className="font-semibold text-ice-100">Audit &amp; Status History</h3>
                  <ul className="mt-2 divide-y divide-ocean-700/70">
                    {(selectedIncident.history || []).map((h) => (
                      <li key={h.id} className="flex items-start justify-between gap-2 py-2">
                        <div>
                          <div className="flex flex-wrap items-center gap-1.5">
                            <StatusPill status={h.status} />
                            {h.actor_role && (
                              <span className="font-mono text-[10px] text-ice-400">
                                {h.actor_role.replaceAll('_', ' ')}
                              </span>
                            )}
                          </div>
                          <p className="mt-1 text-ice-300">{h.comment}</p>
                        </div>
                        <span className="shrink-0 font-mono text-[10px] text-ice-400">{String(h.created_at || '').slice(0, 19).replace('T', ' ')}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 4: MY REPORTS */}
      {tab === 'reports' && (
        <div className="grid gap-5 lg:grid-cols-12">
          <section className={`${card} lg:col-span-4`}>
            <h2 className="text-sm font-semibold text-ice-100">My Reports ({reports.length})</h2>
            {reports.length === 0 ? (
              <p className="mt-3 text-xs text-ice-400">No reports generated yet. Open an incident and click Generate Gemini Report.</p>
            ) : (
              <ul className="mt-3 space-y-2">
                {reports.map((r) => (
                  <li key={r.id}>
                    <button
                      type="button"
                      onClick={() => openReport(r.id)}
                      className={`w-full rounded-lg border p-3 text-left text-xs ${
                        selectedReport?.id === r.id ? 'border-cyan-400/60 bg-cyan-500/10' : 'border-ocean-700 bg-ocean-950/60'
                      }`}
                    >
                      <div className="font-semibold text-ice-100">{r.report?.incident_title || 'Report'}</div>
                      <div className="mt-1 flex justify-between text-[10px] text-ice-400">
                        <span>v{r.version} · {r.state}</span>
                        <span>{r.report?.human_review_status || 'review'}</span>
                      </div>
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={`${card} lg:col-span-8`}>
            {!selectedReport ? (
              <p className="text-xs text-ice-400">Select a report to view sections, edit the draft, review version history, or download the PDF.</p>
            ) : (
              <div className="space-y-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-lg font-semibold text-ice-100">{selectedReport.report?.incident_title}</h2>
                    <p className="font-mono text-[10px] text-ice-400">
                      ID: {selectedReport.id} · v{selectedReport.version} · {selectedReport.report?.human_review_status}
                    </p>
                  </div>
                  <div className="flex flex-wrap gap-2">
                    <button type="button" className={primaryBtn} onClick={() => portalService.downloadReportPdf(selectedReport.id, token)}>
                      <Download className="h-3.5 w-3.5" /> Download PDF
                    </button>
                    <button
                      type="button"
                      disabled={busy}
                      className={secondaryBtn}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          const updated = await portalService.confirmReportReview(selectedReport.id, 'Owner reviewed AI draft and evidence appendix', token);
                          setSelectedReport(updated);
                          setFeedback({ kind: 'success', message: 'Human review confirmed.' });
                          await loadAll();
                        } catch (err) {
                          setFeedback({ kind: 'error', message: err.message });
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Confirm human review
                    </button>
                  </div>
                </div>

                <div className="rounded-lg border border-amber-500/35 bg-amber-500/10 p-2.5 text-[11px] text-amber-200">
                  {selectedReport.report?.ai_vs_field_note || 'AI-generated draft; human review required before external submission.'}
                </div>

                <div className="space-y-2">
                  <label className={labelCls}>
                    <span>Executive Summary (editable draft)</span>
                    <textarea className={`${inputCls} min-h-[100px]`} value={editSummary} onChange={(e) => setEditSummary(e.target.value)} />
                  </label>
                  <div className="flex flex-wrap gap-2">
                    <input className={`${inputCls} max-w-xs`} placeholder="Change note" value={editNote} onChange={(e) => setEditNote(e.target.value)} />
                    <button
                      type="button"
                      disabled={busy}
                      className={secondaryBtn}
                      onClick={async () => {
                        setBusy(true);
                        try {
                          await portalService.editReport(selectedReport.id, { executive_summary: editSummary }, editNote || 'Draft executive summary edit', token);
                          setEditNote('');
                          await openReport(selectedReport.id);
                          await loadAll();
                          setFeedback({ kind: 'success', message: 'New report version saved.' });
                        } catch (err) {
                          setFeedback({ kind: 'error', message: err.message });
                        } finally {
                          setBusy(false);
                        }
                      }}
                    >
                      Save new version
                    </button>
                  </div>
                </div>

                <div>
                  <h3 className="font-semibold text-ice-100">Version History ({reportVersions.length})</h3>
                  <ul className="mt-1 divide-y divide-ocean-700/70">
                    {reportVersions.map((v) => (
                      <li key={v.id} className="flex justify-between py-1.5 text-[11px]">
                        <span>v{v.version} — {v.change_note}</span>
                        <span className="font-mono text-ice-400">{String(v.created_at || '').slice(0, 16).replace('T', ' ')}</span>
                      </li>
                    ))}
                  </ul>
                </div>
              </div>
            )}
          </section>
        </div>
      )}

      {/* TAB 5: NOTIFICATIONS & PROFILE */}
      {tab === 'notifications' && (
        <div className="grid gap-5 lg:grid-cols-2">
          <section className={card}>
            <div className="flex items-center justify-between">
              <h2 className="text-sm font-semibold text-ice-100">Notifications ({notifications.length})</h2>
              {unreadCount > 0 && (
                <button
                  type="button"
                  className={secondaryBtn}
                  onClick={async () => {
                    await portalService.markAllNotificationsRead(token);
                    await loadAll();
                  }}
                >
                  Mark all read
                </button>
              )}
            </div>
            {notifications.length === 0 ? (
              <p className="mt-3 text-xs text-ice-400">No notifications yet.</p>
            ) : (
              <ul className="mt-3 space-y-2 text-xs">
                {notifications.map((n) => (
                  <li
                    key={n.id}
                    className={`rounded-lg border p-3 ${
                      n.read_at ? 'border-ocean-700 bg-ocean-950/40 text-ice-300' : 'border-cyan-500/40 bg-cyan-500/10 text-ice-100'
                    }`}
                  >
                    <div className="flex items-start justify-between gap-2">
                      <div>
                        <div className="font-semibold">{n.title}</div>
                        <p className="mt-0.5 text-[11px]">{n.message}</p>
                        <div className="mt-1 font-mono text-[10px] text-ice-400">
                          Email: {n.email_delivery_status} · {String(n.created_at || '').slice(0, 16).replace('T', ' ')}
                        </div>
                      </div>
                      {!n.read_at && (
                        <button
                          type="button"
                          className={secondaryBtn}
                          onClick={async () => {
                            await portalService.markNotificationRead(n.id, token);
                            await loadAll();
                          }}
                        >
                          Read
                        </button>
                      )}
                    </div>
                  </li>
                ))}
              </ul>
            )}
          </section>

          <section className={card}>
            <h2 className="text-sm font-semibold text-ice-100">Profile &amp; Preferences</h2>
            <form
              className="mt-4 grid gap-3"
              onSubmit={async (e) => {
                e.preventDefault();
                setBusy(true);
                try {
                  await request('/me', { method: 'PATCH', body: JSON.stringify(profileForm) });
                  await refreshUser();
                  setFeedback({ kind: 'success', message: 'Profile saved.' });
                } catch (err) {
                  setFeedback({ kind: 'error', message: err.message });
                } finally {
                  setBusy(false);
                }
              }}
            >
              {['country', 'state', 'district', 'preferred_language'].map((key) => (
                <label key={key} className={labelCls}>
                  <span className="capitalize">{key.replaceAll('_', ' ')}</span>
                  <input
                    className={inputCls}
                    value={profileForm[key] || ''}
                    onChange={(e) => setProfileForm((p) => ({ ...p, [key]: e.target.value }))}
                  />
                </label>
              ))}
              <div>
                <button type="submit" disabled={busy} className={primaryBtn}>
                  Save profile
                </button>
              </div>
            </form>
          </section>
        </div>
      )}
    </div>
  );
}

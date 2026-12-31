import { useCallback, useEffect, useState } from 'react';
import { Link, Navigate, useLocation, useNavigate, useSearchParams } from 'react-router-dom';
import {
  AlertCircle,
  Building2,
  CheckCircle2,
  LogOut,
  RefreshCw,
  Shield,
  ShieldCheck,
  UserCheck,
} from 'lucide-react';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { governmentService } from '../services/governmentService.js';
import PublicResearcherPortalPage from './PublicResearcherPortalPage.jsx';
import GovernmentPortalPage from './GovernmentPortalPage.jsx';

const cardClass =
  'mx-auto max-w-2xl rounded-xl border border-ocean-700 bg-ocean-900/90 p-6 sm:p-8 shadow-lg';
const wideCardClass =
  'mx-auto max-w-5xl space-y-6';
const sectionClass =
  'rounded-xl border border-ocean-700 bg-ocean-900/85 p-5 sm:p-6';
const inputClass =
  'w-full rounded-lg border border-ocean-600 bg-ocean-950 px-3 py-2 text-sm text-ice-100 placeholder:text-ice-400/70 focus:border-cyan-400 focus:outline-none focus:ring-1 focus:ring-cyan-400';
const labelClass = 'grid gap-1.5 text-xs font-medium text-ice-200';
const primaryBtnClass =
  'inline-flex items-center justify-center gap-2 rounded-lg bg-cyan-500 px-4 py-2 text-sm font-semibold text-ocean-950 transition-colors hover:bg-cyan-400 disabled:cursor-not-allowed disabled:opacity-60';
const secondaryBtnClass =
  'inline-flex items-center justify-center gap-1.5 rounded-lg border border-ocean-600 bg-ocean-850 px-3 py-1.5 text-xs font-medium text-ice-200 transition-colors hover:border-cyan-500/50 hover:text-cyan-300 disabled:cursor-not-allowed disabled:opacity-60';

function StatusBanner({ kind, message }) {
  if (!message) return null;
  const isError = kind === 'error';
  return (
    <div
      role={isError ? 'alert' : 'status'}
      className={`mt-4 flex items-start gap-2.5 rounded-lg border p-3 text-sm ${
        isError
          ? 'border-red-500/40 bg-red-500/10 text-red-200'
          : 'border-teal-500/40 bg-teal-500/10 text-teal-200'
      }`}
    >
      {isError ? (
        <AlertCircle className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      ) : (
        <CheckCircle2 className="mt-0.5 h-4 w-4 shrink-0" aria-hidden="true" />
      )}
      <span>{message}</span>
    </div>
  );
}

function IdentityForm({
  title,
  subtitle = 'Account access is verified server-side. Government privileges require manual organization approval.',
  fields,
  submit,
  button = 'Continue',
  footer = null,
  initial = {},
  validate = null,
  notice = null,
  resetOnSuccess = false,
}) {
  const [data, setData] = useState(initial);
  const [feedback, setFeedback] = useState({ kind: '', message: '' });
  const [busy, setBusy] = useState(false);

  const change = (key, value) => setData((prior) => ({ ...prior, [key]: value }));

  const run = async (event) => {
    event.preventDefault();
    setFeedback({ kind: '', message: '' });
    if (validate) {
      const validationError = validate(data);
      if (validationError) {
        setFeedback({ kind: 'error', message: validationError });
        return;
      }
    }
    setBusy(true);
    try {
      const result = await submit(data);
      const message =
        typeof result === 'string'
          ? result
          : result?.message || result?.status || 'Request completed.';
      setFeedback({ kind: 'success', message });
      if (resetOnSuccess) setData(initial);
    } catch (error) {
      setFeedback({ kind: 'error', message: error?.message || 'Request failed.' });
    } finally {
      setBusy(false);
    }
  };

  return (
    <section className={cardClass}>
      <h1 className="text-2xl font-semibold tracking-tight text-ice-100">{title}</h1>
      <p className="mt-1.5 text-sm text-ice-300">{subtitle}</p>
      {notice && (
        <div className="mt-4 rounded-lg border border-amber-500/35 bg-amber-500/10 p-3 text-xs text-amber-200">
          {notice}
        </div>
      )}
      <form className="mt-6 grid gap-4" onSubmit={run}>
        {fields.map((field) => {
          const [key, name, type = 'text', required = true, extra = {}] = field;
          if (type === 'checkbox') {
            return (
              <label key={key} className="flex items-start gap-2.5 text-xs text-ice-200">
                <input
                  className="mt-0.5 h-4 w-4 rounded border-ocean-600 bg-ocean-950 accent-cyan-400"
                  type="checkbox"
                  required={required}
                  checked={Boolean(data[key])}
                  onChange={(e) => change(key, e.target.checked)}
                />
                <span>{name}</span>
              </label>
            );
          }
          return (
            <label key={key} className={labelClass}>
              <span>
                {name}
                {required ? <span className="ml-1 text-cyan-400">*</span> : null}
              </span>
              <input
                className={inputClass}
                type={type}
                required={required}
                minLength={extra.minLength}
                maxLength={extra.maxLength}
                placeholder={extra.placeholder}
                autoComplete={extra.autoComplete}
                value={data[key] ?? ''}
                onChange={(e) => change(key, e.target.value)}
              />
            </label>
          );
        })}
        <button type="submit" disabled={busy} className={primaryBtnClass}>
          {busy ? 'Working…' : button}
        </button>
      </form>
      <StatusBanner kind={feedback.kind} message={feedback.message} />
      {footer && <div className="mt-6 border-t border-ocean-700 pt-4 text-xs text-cyan-300">{footer}</div>}
    </section>
  );
}

export function RequireAuth({ children, roles = null }) {
  const { isAuthenticated, user, loading } = useIdentity();
  const location = useLocation();

  if (loading) {
    return (
      <section className={cardClass}>
        <div className="flex items-center gap-3 text-sm text-ice-200">
          <RefreshCw className="h-4 w-4 animate-spin text-cyan-400" aria-hidden="true" />
          <span>Verifying active session…</span>
        </div>
      </section>
    );
  }

  if (!isAuthenticated) {
    return <Navigate to="/login" state={{ from: location }} replace />;
  }

  if (roles && roles.length > 0 && !roles.includes(user?.role)) {
    return (
      <section className={cardClass}>
        <div className="flex items-start gap-3">
          <Shield className="mt-0.5 h-5 w-5 text-amber-400" aria-hidden="true" />
          <div>
            <h1 className="text-xl font-semibold text-ice-100">Access Restricted</h1>
            <p className="mt-1 text-sm text-ice-300">
              Your current role (<span className="font-mono text-cyan-300">{user?.role}</span>) does
              not have permission to open this page.
            </p>
            <div className="mt-4">
              <Link className={secondaryBtnClass} to="/portal">
                Return to my portal
              </Link>
            </div>
          </div>
        </div>
      </section>
    );
  }

  return children;
}

const commonRegistrationFields = [
  ['full_name', 'Full name', 'text', true, { minLength: 2, autoComplete: 'name' }],
  ['email', 'Email address', 'email', true, { autoComplete: 'email' }],
  ['password', 'Password (minimum 12 characters)', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
  ['confirm_password', 'Confirm password', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
  ['country', 'Country', 'text', true, { minLength: 2 }],
  ['state', 'State / UT', 'text', true, { minLength: 1 }],
  ['district', 'District', 'text', true, { minLength: 1 }],
  ['preferred_language', 'Preferred language', 'text', true, { placeholder: 'en' }],
  ['consent', 'I agree to the platform data handling and privacy terms.', 'checkbox', true],
];

const validateRegistration = (data) => {
  if (data.password !== data.confirm_password) return 'Passwords do not match.';
  if (!data.password?.trim()) return 'Password cannot be blank or whitespace only.';
  if (!data.consent) return 'You must agree to the privacy terms to register.';
  return null;
};

export function PublicRegistrationPage() {
  const { request } = useIdentity();
  return (
    <IdentityForm
      title="Public User Registration"
      subtitle="Create a public account to record environmental observations and manage your own incidents."
      fields={[
        ...commonRegistrationFields,
        ['phone', 'Phone (optional)', 'tel', false, { autoComplete: 'tel' }],
      ]}
      initial={{ country: 'India', preferred_language: 'en' }}
      validate={validateRegistration}
      submit={(d) => {
        const { confirm_password, ...payload } = d;
        return request('/register/public', {
          method: 'POST',
          body: JSON.stringify({ ...payload, phone: payload.phone || null }),
        });
      }}
      button="Create public account"
      resetOnSuccess
      footer={
        <div className="flex flex-wrap gap-3">
          <Link className="hover:underline" to="/login">Already have an account? Sign in</Link>
          <Link className="hover:underline" to="/verify-email">Verify email / resend link</Link>
          <Link className="hover:underline" to="/register/researcher">Register as researcher</Link>
        </div>
      }
    />
  );
}

export function ResearcherRegistrationPage() {
  const { request } = useIdentity();
  return (
    <IdentityForm
      title="Researcher Registration"
      subtitle="Register with your research affiliation. Affiliation remains marked unverified until reviewed."
      fields={[
        ...commonRegistrationFields,
        ['institution', 'Institution', 'text', true, { minLength: 2 }],
        ['research_affiliation', 'Research affiliation / laboratory', 'text', true, { minLength: 2 }],
        ['research_domain', 'Research domain', 'text', true, { minLength: 2 }],
        [
          'monitoring_interests',
          'Monitoring interests (comma separated)',
          'text',
          false,
          { placeholder: 'coral bleaching, marine debris, HAB' },
        ],
      ]}
      initial={{ country: 'India', preferred_language: 'en' }}
      validate={validateRegistration}
      submit={(d) => {
        const { confirm_password, monitoring_interests, ...payload } = d;
        return request('/register/researcher', {
          method: 'POST',
          body: JSON.stringify({
            ...payload,
            monitoring_interests: (monitoring_interests || '')
              .split(',')
              .map((x) => x.trim())
              .filter(Boolean),
          }),
        });
      }}
      button="Create researcher account"
      resetOnSuccess
      footer={
        <div className="flex flex-wrap gap-3">
          <Link className="hover:underline" to="/login">Sign in</Link>
          <Link className="hover:underline" to="/verify-email">Verify email</Link>
          <Link className="hover:underline" to="/register/public">Public registration</Link>
        </div>
      }
    />
  );
}

export function GovernmentApplicationPage() {
  const { request } = useIdentity();
  return (
    <IdentityForm
      title="Government Organization Application"
      subtitle="Submit organization and jurisdiction details for manual platform administrator review."
      notice="Pilot Notice: Submitting this application does not create or imply an official government partnership or verification. Approved accounts are labelled as pilot accounts."
      fields={[
        ['department_name', 'Department / agency name', 'text', true, { minLength: 2 }],
        ['organization_type', 'Organization type', 'text', true, { placeholder: 'State pollution board / coastal authority' }],
        ['official_email', 'Official email address', 'email', true],
        ['state', 'State / UT jurisdiction', 'text', true, { minLength: 2 }],
        ['district', 'District jurisdiction', 'text', true, { minLength: 2 }],
        ['official_website', 'Official website (https://…)', 'url', true, { placeholder: 'https://example.gov.in' }],
        [
          'authorization_document_reference',
          'Authorization document reference',
          'text',
          true,
          { minLength: 2, placeholder: 'Reference number or document ID (no file upload in this batch)' },
        ],
        ['contact_name', 'Contact person full name', 'text', true, { minLength: 2 }],
      ]}
      submit={async (d) => {
        const res = await request('/organizations/apply', {
          method: 'POST',
          body: JSON.stringify(d),
        });
        return `Application submitted (Ref: ${res.organization_id}). Status: ${res.status}. Acknowledgement email: ${res.applicant_acknowledgement_status}.`;
      }}
      button="Submit for platform review"
      resetOnSuccess
      footer={
        <div className="flex flex-wrap gap-3">
          <Link className="hover:underline" to="/government/activate">Have an invitation token? Activate</Link>
          <Link className="hover:underline" to="/login">Sign in</Link>
        </div>
      }
    />
  );
}

export function LoginPage() {
  const { login, isAuthenticated, loading } = useIdentity();
  const navigate = useNavigate();
  const location = useLocation();
  const target = location.state?.from?.pathname || '/portal';

  if (!loading && isAuthenticated) {
    return <Navigate to={target} replace />;
  }

  return (
    <IdentityForm
      title="Sign in"
      subtitle="Sign in with your verified AI Ocean Intelligence account."
      fields={[
        ['email', 'Email address', 'email', true, { autoComplete: 'email' }],
        ['password', 'Password', 'password', true, { autoComplete: 'current-password' }],
      ]}
      submit={async (d) => {
        const res = await login(d);
        navigate(target, { replace: true });
        return { message: `Signed in as ${res.user.role}` };
      }}
      button="Sign in"
      footer={
        <div className="flex flex-wrap gap-x-4 gap-y-2">
          <Link className="hover:underline" to="/register/public">Public registration</Link>
          <Link className="hover:underline" to="/register/researcher">Researcher registration</Link>
          <Link className="hover:underline" to="/government/apply">Government application</Link>
          <Link className="hover:underline" to="/verify-email">Verify email</Link>
          <Link className="hover:underline" to="/password-reset">Reset password</Link>
        </div>
      }
    />
  );
}

export function PasswordResetRequestPage() {
  const { request } = useIdentity();
  return (
    <IdentityForm
      title="Request Password Reset"
      subtitle="Enter your registered email address. If the account exists, a single-use reset link (valid for 30 minutes) will be emailed."
      fields={[['email', 'Email address', 'email', true, { autoComplete: 'email' }]]}
      submit={(d) =>
        request('/password-reset/request', { method: 'POST', body: JSON.stringify(d) })
      }
      button="Send reset instructions"
      footer={
        <div className="flex flex-wrap gap-3">
          <Link className="hover:underline" to="/password-reset/complete">Have a reset token?</Link>
          <Link className="hover:underline" to="/login">Back to sign in</Link>
        </div>
      }
    />
  );
}

export function PasswordResetPage() {
  const { request } = useIdentity();
  const [params] = useSearchParams();
  return (
    <IdentityForm
      title="Set a New Password"
      subtitle="Use the single-use reset token from your email. Updating your password revokes all active sessions."
      fields={[
        ['token', 'Reset token', 'text', true, { minLength: 20 }],
        ['password', 'New password (minimum 12 characters)', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
        ['confirm_password', 'Confirm new password', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
      ]}
      initial={{ token: params.get('token') || '' }}
      validate={(d) => (d.password !== d.confirm_password ? 'Passwords do not match.' : null)}
      submit={async (d) => {
        const res = await request('/password-reset/complete', {
          method: 'POST',
          body: JSON.stringify({ token: d.token.trim(), password: d.password }),
        });
        return `Password updated. Revoked ${res.sessions_revoked ?? 0} active session(s). You can now sign in.`;
      }}
      button="Update password"
      resetOnSuccess
      footer={<Link className="hover:underline" to="/login">Proceed to sign in</Link>}
    />
  );
}

export function VerifyEmailPage() {
  const { request } = useIdentity();
  const [params] = useSearchParams();
  const urlToken = params.get('token') || '';

  return (
    <div className="space-y-6">
      <IdentityForm
        title="Verify Email Address"
        subtitle="Paste the single-use token from your verification email (or open the link directly)."
        fields={[['token', 'Verification token', 'text', true, { minLength: 20 }]]}
        initial={{ token: urlToken }}
        submit={async (d) => {
          const res = await request('/verify-email', {
            method: 'POST',
            body: JSON.stringify({ token: d.token.trim() }),
          });
          return `Email verified for ${res.role}. You can now sign in.`;
        }}
        button="Verify email"
        footer={<Link className="hover:underline" to="/login">Sign in after verification</Link>}
      />

      <IdentityForm
        title="Resend Verification Email"
        subtitle="Didn’t receive your verification link or did it expire? Request a new link."
        fields={[['email', 'Registered email address', 'email', true]]}
        submit={(d) =>
          request('/verification/resend', { method: 'POST', body: JSON.stringify(d) })
        }
        button="Resend verification email"
      />
    </div>
  );
}

export function GovernmentOfficerActivationPage() {
  const { request } = useIdentity();
  const [params] = useSearchParams();
  return (
    <IdentityForm
      title="Activate Government Portal Invitation"
      subtitle="Set a password for your invited pilot organization account using the single-use invitation token."
      notice="Pilot account activation requires a platform-approved organization."
      fields={[
        ['token', 'Invitation token', 'text', true, { minLength: 20 }],
        ['password', 'Choose a password (minimum 12 characters)', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
        ['confirm_password', 'Confirm password', 'password', true, { minLength: 12, autoComplete: 'new-password' }],
      ]}
      initial={{ token: params.get('token') || '' }}
      validate={(d) => (d.password !== d.confirm_password ? 'Passwords do not match.' : null)}
      submit={async (d) => {
        const res = await request('/officers/activate', {
          method: 'POST',
          body: JSON.stringify({ token: d.token.trim(), password: d.password }),
        });
        return `Invitation activated with role ${res.role}. You can now sign in.`;
      }}
      button="Activate account"
      resetOnSuccess
      footer={<Link className="hover:underline" to="/login">Sign in to portal</Link>}
    />
  );
}

function ProfileEditor({ user, request, onUpdated }) {
  const [form, setForm] = useState({
    country: user.country || '',
    state: user.state || '',
    district: user.district || '',
    preferred_language: user.preferred_language || 'en',
    monitoring_areas: Array.isArray(user.monitoring_areas) ? user.monitoring_areas.join(', ') : '',
  });
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState({ kind: '', message: '' });

  const save = async (event) => {
    event.preventDefault();
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      await request('/me', {
        method: 'PATCH',
        body: JSON.stringify({
          country: form.country.trim(),
          state: form.state.trim(),
          district: form.district.trim(),
          preferred_language: form.preferred_language.trim(),
          monitoring_areas: form.monitoring_areas
            .split(',')
            .map((x) => x.trim())
            .filter(Boolean),
        }),
      });
      await onUpdated();
      setFeedback({ kind: 'success', message: 'Profile preferences saved.' });
    } catch (error) {
      setFeedback({ kind: 'error', message: error.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className={sectionClass}>
      <h2 className="text-base font-semibold text-ice-100">Account Profile</h2>
      <p className="mt-1 text-xs text-ice-400">
        Update location preferences. Role, verification status, and organization assignment are server-controlled.
      </p>
      <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={save}>
        <label className={labelClass}>
          <span>Country</span>
          <input
            className={inputClass}
            value={form.country}
            onChange={(e) => setForm((p) => ({ ...p, country: e.target.value }))}
          />
        </label>
        <label className={labelClass}>
          <span>State / UT</span>
          <input
            className={inputClass}
            value={form.state}
            onChange={(e) => setForm((p) => ({ ...p, state: e.target.value }))}
          />
        </label>
        <label className={labelClass}>
          <span>District</span>
          <input
            className={inputClass}
            value={form.district}
            onChange={(e) => setForm((p) => ({ ...p, district: e.target.value }))}
          />
        </label>
        <label className={labelClass}>
          <span>Preferred language</span>
          <input
            className={inputClass}
            value={form.preferred_language}
            onChange={(e) => setForm((p) => ({ ...p, preferred_language: e.target.value }))}
          />
        </label>
        <label className={`${labelClass} sm:col-span-2`}>
          <span>Monitoring areas (comma separated)</span>
          <input
            className={inputClass}
            value={form.monitoring_areas}
            placeholder="Arabian Sea, Goa coast"
            onChange={(e) => setForm((p) => ({ ...p, monitoring_areas: e.target.value }))}
          />
        </label>
        <div className="sm:col-span-2">
          <button type="submit" disabled={busy} className={primaryBtnClass}>
            {busy ? 'Saving…' : 'Save profile'}
          </button>
        </div>
      </form>
      <StatusBanner kind={feedback.kind} message={feedback.message} />
    </div>
  );
}

function OwnedRecordsPanel({ request, user }) {
  const [incidents, setIncidents] = useState([]);
  const [reports, setReports] = useState([]);
  const [loading, setLoading] = useState(true);
  const [error, setError] = useState('');
  const [title, setTitle] = useState('');
  const [description, setDescription] = useState('');
  const [stateVal, setStateVal] = useState(user.state || '');
  const [districtVal, setDistrictVal] = useState(user.district || '');
  const [lat, setLat] = useState('');
  const [lon, setLon] = useState('');
  const [busy, setBusy] = useState(false);
  const [feedback, setFeedback] = useState({ kind: '', message: '' });

  const load = useCallback(async () => {
    setLoading(true);
    setError('');
    try {
      const [incRes, repRes] = await Promise.all([
        request('/incidents'),
        request('/reports'),
      ]);
      setIncidents(incRes.incidents || []);
      setReports(repRes.reports || []);
    } catch (err) {
      setError(err.message);
    } finally {
      setLoading(false);
    }
  }, [request]);

  useEffect(() => {
    load();
  }, [load]);

  const createIncident = async (event) => {
    event.preventDefault();
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      const hasCoords = lat.trim() !== '' && lon.trim() !== '';
      const payload = {
        title: title.trim(),
        description: description.trim(),
        input_source: 'authenticated_portal',
        evidence: [],
        location: hasCoords
          ? {
              latitude: Number(lat),
              longitude: Number(lon),
              crs: 'EPSG:4326',
              location_source: 'user_selected',
              visibility: 'restricted',
              state: stateVal.trim() || undefined,
              district: districtVal.trim() || undefined,
            }
          : null,
      };
      const created = await request('/incidents', {
        method: 'POST',
        body: JSON.stringify(payload),
      });
      setTitle('');
      setDescription('');
      setLat('');
      setLon('');
      setFeedback({ kind: 'success', message: `Private incident created (${created.id}).` });
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  return (
    <div className="space-y-6">
      <div className={sectionClass}>
        <h2 className="text-base font-semibold text-ice-100">Create Private Incident</h2>
        <p className="mt-1 text-xs text-ice-400">
          Incidents created here are owned by your account and kept private by default.
        </p>
        <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={createIncident}>
          <label className={`${labelClass} sm:col-span-2`}>
            <span>Title</span>
            <input className={inputClass} required minLength={3} value={title} onChange={(e) => setTitle(e.target.value)} />
          </label>
          <label className={`${labelClass} sm:col-span-2`}>
            <span>Description</span>
            <input className={inputClass} required minLength={5} value={description} onChange={(e) => setDescription(e.target.value)} />
          </label>
          <label className={labelClass}>
            <span>Latitude (optional)</span>
            <input className={inputClass} type="number" step="any" min="-90" max="90" value={lat} onChange={(e) => setLat(e.target.value)} />
          </label>
          <label className={labelClass}>
            <span>Longitude (optional)</span>
            <input className={inputClass} type="number" step="any" min="-180" max="180" value={lon} onChange={(e) => setLon(e.target.value)} />
          </label>
          <label className={labelClass}>
            <span>State (optional)</span>
            <input className={inputClass} value={stateVal} onChange={(e) => setStateVal(e.target.value)} />
          </label>
          <label className={labelClass}>
            <span>District (optional)</span>
            <input className={inputClass} value={districtVal} onChange={(e) => setDistrictVal(e.target.value)} />
          </label>
          <div className="sm:col-span-2">
            <button type="submit" disabled={busy} className={primaryBtnClass}>
              {busy ? 'Creating…' : 'Create incident'}
            </button>
          </div>
        </form>
        <StatusBanner kind={feedback.kind} message={feedback.message} />
      </div>

      <div className={sectionClass}>
        <div className="flex items-center justify-between gap-3">
          <h2 className="text-base font-semibold text-ice-100">
            My Incidents ({incidents.length}) &amp; Reports ({reports.length})
          </h2>
          <button type="button" className={secondaryBtnClass} onClick={load}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" />
            Refresh
          </button>
        </div>
        {error && <StatusBanner kind="error" message={error} />}
        {loading ? (
          <p className="mt-3 text-xs text-ice-400">Loading your records…</p>
        ) : incidents.length === 0 ? (
          <p className="mt-3 text-xs text-ice-400">No owned incidents recorded yet.</p>
        ) : (
          <ul className="mt-4 divide-y divide-ocean-700/70 text-xs">
            {incidents.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                <div>
                  <p className="font-medium text-ice-100">{item.title || item.id}</p>
                  <p className="font-mono text-[11px] text-ice-400">{item.id}</p>
                </div>
                <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] text-cyan-300">
                  {item.ownership_visibility || 'private'}
                </span>
              </li>
            ))}
          </ul>
        )}
      </div>
    </div>
  );
}

function GovernmentPortalPanel({ request, user }) {
  const isGovAdmin = user.role === 'government_admin';
  const [incidents, setIncidents] = useState([]);
  const [officers, setOfficers] = useState([]);
  const [error, setError] = useState('');
  const [feedback, setFeedback] = useState({ kind: '', message: '' });
  const [invite, setInvite] = useState({
    full_name: '',
    email: '',
    role: 'government_officer',
    state: user.organization?.state || user.state || '',
    district: user.organization?.district || user.district || '',
  });
  const [busy, setBusy] = useState(false);

  const load = useCallback(async () => {
    setError('');
    try {
      const incRes = await request('/government/incidents');
      setIncidents(incRes.incidents || []);
      if (isGovAdmin && user.organization_id) {
        const offRes = await request(`/organizations/${user.organization_id}/officers`);
        setOfficers(offRes.officers || []);
      }
    } catch (err) {
      setError(err.message);
    }
  }, [request, isGovAdmin, user.organization_id]);

  useEffect(() => {
    load();
  }, [load]);

  const sendInvite = async (event) => {
    event.preventDefault();
    setBusy(true);
    setFeedback({ kind: '', message: '' });
    try {
      const res = await request(`/organizations/${user.organization_id}/officers/invite`, {
        method: 'POST',
        body: JSON.stringify(invite),
      });
      setFeedback({
        kind: 'success',
        message: `Invitation created (${res.role}). Email delivery: ${res.delivery_status}.`,
      });
      setInvite((p) => ({ ...p, full_name: '', email: '' }));
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setBusy(false);
    }
  };

  const assignIncident = async (incidentId, officerUserId) => {
    if (!officerUserId) return;
    setFeedback({ kind: '', message: '' });
    try {
      await request(`/government/incidents/${incidentId}/assign`, {
        method: 'POST',
        body: JSON.stringify({ officer_user_id: officerUserId }),
      });
      setFeedback({ kind: 'success', message: `Incident ${incidentId} assigned.` });
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const activeOfficers = officers.filter((o) => o.account_status === 'active');

  return (
    <div className="space-y-6">
      <div className={sectionClass}>
        <div className="flex items-center justify-between">
          <div>
            <h2 className="text-base font-semibold text-ice-100">
              {isGovAdmin ? 'Jurisdiction Incidents' : 'Assigned Incidents'} ({incidents.length})
            </h2>
            <p className="mt-1 text-xs text-ice-400">
              Strictly scoped to your approved organization and jurisdiction.
            </p>
          </div>
          <button type="button" className={secondaryBtnClass} onClick={load}>
            <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh
          </button>
        </div>
        {error && <StatusBanner kind="error" message={error} />}
        <StatusBanner kind={feedback.kind} message={feedback.message} />
        {incidents.length === 0 ? (
          <p className="mt-3 text-xs text-ice-400">No incidents currently in your scope.</p>
        ) : (
          <ul className="mt-4 divide-y divide-ocean-700/70 text-xs">
            {incidents.map((item) => (
              <li key={item.id} className="flex flex-wrap items-center justify-between gap-3 py-3">
                <div>
                  <p className="font-medium text-ice-100">{item.title || item.id}</p>
                  <p className="text-[11px] text-ice-400">
                    {item.location?.district}, {item.location?.state} · Assigned:{' '}
                    <span className="font-mono">{item.assigned_user_id || 'Unassigned'}</span>
                  </p>
                </div>
                {isGovAdmin && activeOfficers.length > 0 && (
                  <select
                    aria-label={`Assign ${item.id}`}
                    className="rounded border border-ocean-600 bg-ocean-950 px-2 py-1 text-xs text-ice-100"
                    defaultValue=""
                    onChange={(e) => assignIncident(item.id, e.target.value)}
                  >
                    <option value="">Assign officer…</option>
                    {activeOfficers.map((o) => (
                      <option key={o.user_id} value={o.user_id}>
                        {o.full_name || o.email} ({o.role})
                      </option>
                    ))}
                  </select>
                )}
              </li>
            ))}
          </ul>
        )}
      </div>

      {isGovAdmin && user.organization_id && (
        <div className={sectionClass}>
          <h2 className="text-base font-semibold text-ice-100">Organization Officers ({officers.length})</h2>
          <form className="mt-4 grid gap-3 sm:grid-cols-2" onSubmit={sendInvite}>
            <label className={labelClass}>
              <span>Full name</span>
              <input className={inputClass} required value={invite.full_name} onChange={(e) => setInvite((p) => ({ ...p, full_name: e.target.value }))} />
            </label>
            <label className={labelClass}>
              <span>Official email</span>
              <input className={inputClass} type="email" required value={invite.email} onChange={(e) => setInvite((p) => ({ ...p, email: e.target.value }))} />
            </label>
            <label className={labelClass}>
              <span>Role</span>
              <select className={inputClass} value={invite.role} onChange={(e) => setInvite((p) => ({ ...p, role: e.target.value }))}>
                <option value="government_officer">Government Officer</option>
                <option value="field_officer">Field Officer</option>
                <option value="resolution_verifier">Resolution Verifier</option>
              </select>
            </label>
            <div className="flex items-end">
              <button type="submit" disabled={busy} className={`${primaryBtnClass} w-full`}>
                {busy ? 'Inviting…' : 'Send pilot invitation'}
              </button>
            </div>
          </form>
          {officers.length > 0 && (
            <ul className="mt-4 divide-y divide-ocean-700/70 text-xs">
              {officers.map((o) => (
                <li key={o.user_id} className="flex flex-wrap items-center justify-between gap-2 py-2.5">
                  <div>
                    <p className="font-medium text-ice-100">{o.full_name || o.user_id}</p>
                    <p className="text-[11px] text-ice-400">
                      {o.email} · {o.role} · {o.status}
                    </p>
                  </div>
                  <div className="flex gap-2">
                    {o.account_status === 'pending_invitation' && (
                      <button
                        type="button"
                        className={secondaryBtnClass}
                        onClick={async () => {
                          try {
                            const r = await request(
                              `/organizations/${user.organization_id}/officers/${o.user_id}/resend-invitation`,
                              { method: 'POST' }
                            );
                            setFeedback({ kind: 'success', message: `Invitation resent (${r.delivery_status}).` });
                          } catch (err) {
                            setFeedback({ kind: 'error', message: err.message });
                          }
                        }}
                      >
                        Resend invite
                      </button>
                    )}
                    {o.user_id !== user.id && o.role !== 'government_admin' && o.account_status !== 'suspended' && (
                      <button
                        type="button"
                        className={secondaryBtnClass}
                        onClick={async () => {
                          try {
                            await request(
                              `/organizations/${user.organization_id}/officers/${o.user_id}/suspend`,
                              { method: 'POST', body: JSON.stringify({ reason: 'Suspended by organization admin' }) }
                            );
                            setFeedback({ kind: 'success', message: 'Officer suspended and sessions revoked.' });
                            await load();
                          } catch (err) {
                            setFeedback({ kind: 'error', message: err.message });
                          }
                        }}
                      >
                        Suspend
                      </button>
                    )}
                  </div>
                </li>
              ))}
            </ul>
          )}
        </div>
      )}
    </div>
  );
}

export function ProtectedPortalPage() {
  const { user, logout, request, refreshUser } = useIdentity();
  const navigate = useNavigate();

  if (!user) return null;

  const role = user.role;
  const isPublicOrResearcher = role === 'public_user' || role === 'researcher';
  const isGov = role.startsWith('government_') || role === 'field_officer' || role === 'resolution_verifier';

  if (isPublicOrResearcher) {
    return <PublicResearcherPortalPage />;
  }

  if (isGov) {
    return <GovernmentPortalPage />;
  }

  return (
    <div className={wideCardClass}>
      <section className={sectionClass}>
        <div className="flex flex-wrap items-start justify-between gap-4">
          <div>
            <div className="flex flex-wrap items-center gap-2 text-xs">
              <span className="inline-flex items-center gap-1 rounded border border-cyan-500/40 bg-cyan-500/10 px-2 py-0.5 font-mono text-cyan-300">
                <UserCheck className="h-3 w-3" aria-hidden="true" />
                {role.replaceAll('_', ' ')}
              </span>
              {user.email_verified && (
                <span className="rounded border border-teal-500/40 bg-teal-500/10 px-2 py-0.5 text-teal-300">
                  Email verified
                </span>
              )}
            </div>
            <h1 className="mt-2 text-2xl font-semibold text-ice-100">
              Platform Administration Portal
            </h1>
            <p className="mt-1 text-sm text-ice-300">
              Welcome, <span className="font-medium text-ice-100">{user.full_name}</span> ({user.email}).
            </p>
          </div>
          <div className="flex flex-wrap items-center gap-2">
            <Link className={primaryBtnClass} to="/admin/organizations">
              <ShieldCheck className="h-4 w-4" aria-hidden="true" />
              Organization Review
            </Link>
            <Link className={secondaryBtnClass} to="/government">
              <Building2 className="h-3.5 w-3.5" aria-hidden="true" />
              Government Case Queue
            </Link>
            <button
              type="button"
              className={secondaryBtnClass}
              onClick={async () => {
                await logout();
                navigate('/login');
              }}
            >
              <LogOut className="h-3.5 w-3.5" aria-hidden="true" />
              Sign out
            </button>
          </div>
        </div>
      </section>

      <ProfileEditor user={user} request={request} onUpdated={refreshUser} />

      <section className="grid gap-3 sm:grid-cols-3">
        <Link className="rounded-xl border border-ocean-700 bg-ocean-900/75 p-4 text-sm font-medium text-ice-100 hover:border-cyan-500/40" to="/marine-map">
          Explore Marine Map
        </Link>
        <Link className="rounded-xl border border-ocean-700 bg-ocean-900/75 p-4 text-sm font-medium text-ice-100 hover:border-cyan-500/40" to="/environmental-intelligence">
          Environmental Intelligence
        </Link>
        <Link className="rounded-xl border border-ocean-700 bg-ocean-900/75 p-4 text-sm font-medium text-ice-100 hover:border-cyan-500/40" to="/ai-report-center">
          AI Report Center
        </Link>
      </section>
    </div>
  );
}

export function PlatformAdminConsolePage() {
  const { request, token } = useIdentity();
  const [filter, setFilter] = useState('pending_review');
  const [orgs, setOrgs] = useState([]);
  const [verifiedOrgs, setVerifiedOrgs] = useState([]);
  const [unroutedIncidents, setUnroutedIncidents] = useState([]);
  const [auditLogs, setAuditLogs] = useState([]);
  const [reasonByOrg, setReasonByOrg] = useState({});
  const [inviteByOrg, setInviteByOrg] = useState({});
  const [geoByOrg, setGeoByOrg] = useState({});
  const [geoNoteByOrg, setGeoNoteByOrg] = useState({});
  const [routeTargetByInc, setRouteTargetByInc] = useState({});
  const [routeReasonByInc, setRouteReasonByInc] = useState({});
  const [feedback, setFeedback] = useState({ kind: '', message: '' });
  const [loading, setLoading] = useState(true);

  const load = useCallback(async () => {
    setLoading(true);
    try {
      const qs = filter === 'all' ? '' : `?status=${filter}`;
      const [orgRes, verifiedRes, logRes, unroutedRes] = await Promise.all([
        request(`/organizations${qs}`),
        request('/organizations?status=verified'),
        request('/audit-logs?limit=40'),
        token
          ? governmentService.listCases(token, { routing_status: 'manual_routing_required' }).catch(() => ({ incidents: [] }))
          : Promise.resolve({ incidents: [] }),
      ]);
      const loadedOrgs = orgRes.organizations || [];
      setOrgs(loadedOrgs);
      setVerifiedOrgs(verifiedRes.organizations || []);
      setAuditLogs(logRes.audit_logs || []);
      setUnroutedIncidents((unroutedRes.incidents || []).filter((inc) => !inc.assigned_organization_id));
      setGeoByOrg((prev) => {
        const next = { ...prev };
        for (const o of loadedOrgs) {
          if (o.jurisdiction && next[o.id] === undefined) {
            next[o.id] = JSON.stringify(o.jurisdiction, null, 2);
          }
        }
        return next;
      });
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    } finally {
      setLoading(false);
    }
  }, [request, filter, token]);

  useEffect(() => {
    load();
  }, [load]);

  const decide = async (orgId, action) => {
    setFeedback({ kind: '', message: '' });
    try {
      if (action === 'approve') {
        const res = await request(`/organizations/${orgId}/approve`, {
          method: 'POST',
          body: JSON.stringify({ reason: reasonByOrg[orgId] || undefined }),
        });
        setFeedback({ kind: 'success', message: `Organization approved (email: ${res.notification_status}).` });
      } else {
        const reason = (reasonByOrg[orgId] || '').trim();
        if (reason.length < 4) {
          setFeedback({ kind: 'error', message: 'Provide a rejection reason (at least 4 characters).' });
          return;
        }
        const res = await request(`/organizations/${orgId}/reject`, {
          method: 'POST',
          body: JSON.stringify({ reason }),
        });
        setFeedback({ kind: 'success', message: `Organization rejected (email: ${res.notification_status}).` });
      }
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const inviteAdmin = async (org) => {
    const form = inviteByOrg[org.id] || {};
    setFeedback({ kind: '', message: '' });
    try {
      const res = await request(`/organizations/${org.id}/admins/invite`, {
        method: 'POST',
        body: JSON.stringify({
          full_name: form.full_name || '',
          email: form.email || '',
          role: 'government_admin',
          state: org.state,
          district: org.district,
        }),
      });
      setFeedback({ kind: 'success', message: `Organization admin invited (email: ${res.delivery_status}).` });
      setInviteByOrg((p) => ({ ...p, [org.id]: { full_name: '', email: '' } }));
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const saveJurisdiction = async (org) => {
    setFeedback({ kind: '', message: '' });
    let parsed;
    try {
      parsed = JSON.parse(geoByOrg[org.id] || '');
    } catch {
      setFeedback({ kind: 'error', message: 'Invalid GeoJSON syntax. Provide a valid Polygon or MultiPolygon JSON object.' });
      return;
    }
    try {
      await governmentService.setOrganizationJurisdiction(
        org.id,
        {
          type: parsed?.type,
          coordinates: parsed?.coordinates,
          source_note: geoNoteByOrg[org.id] || undefined,
        },
        token
      );
      setFeedback({ kind: 'success', message: `GeoJSON jurisdiction verified and saved for ${org.department_name}.` });
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  const routeIncident = async (inc) => {
    const organizationId = routeTargetByInc[inc.id];
    const reason = (routeReasonByInc[inc.id] || '').trim();
    if (!organizationId || reason.length < 4) {
      setFeedback({ kind: 'error', message: 'Select a verified organization and provide a routing reason (min 4 characters).' });
      return;
    }
    try {
      await governmentService.manuallyRouteIncident(inc.id, { organization_id: organizationId, reason }, token);
      setFeedback({ kind: 'success', message: `Incident ${inc.id} manually routed.` });
      await load();
    } catch (err) {
      setFeedback({ kind: 'error', message: err.message });
    }
  };

  return (
    <div className={wideCardClass}>
      <section className={sectionClass}>
        <div className="flex flex-wrap items-center justify-between gap-3">
          <div>
            <h1 className="flex items-center gap-2 text-xl font-semibold text-ice-100">
              <Building2 className="h-5 w-5 text-cyan-400" aria-hidden="true" />
              Organization Review Console
            </h1>
            <p className="mt-1 text-xs text-ice-400">
              Manual platform review only. Approved organizations remain pilot-labelled.
            </p>
          </div>
          <div className="flex items-center gap-2">
            <select
              className="rounded-lg border border-ocean-600 bg-ocean-950 px-3 py-1.5 text-xs text-ice-100"
              value={filter}
              onChange={(e) => setFilter(e.target.value)}
            >
              <option value="pending_review">Pending review</option>
              <option value="verified">Approved (pilot)</option>
              <option value="rejected">Rejected</option>
              <option value="all">All</option>
            </select>
            <button type="button" className={secondaryBtnClass} onClick={load}>
              <RefreshCw className="h-3.5 w-3.5" aria-hidden="true" /> Refresh
            </button>
          </div>
        </div>
        <StatusBanner kind={feedback.kind} message={feedback.message} />
        {loading ? (
          <p className="mt-4 text-xs text-ice-400">Loading applications…</p>
        ) : orgs.length === 0 ? (
          <p className="mt-4 text-xs text-ice-400">No organizations match this filter.</p>
        ) : (
          <div className="mt-4 space-y-4">
            {orgs.map((org) => (
              <div key={org.id} className="rounded-lg border border-ocean-700 bg-ocean-950/60 p-4 text-xs">
                <div className="flex flex-wrap items-start justify-between gap-2">
                  <div>
                    <h2 className="text-sm font-semibold text-ice-100">{org.department_name}</h2>
                    <p className="mt-0.5 text-ice-300">
                      {org.organization_type} · {org.district}, {org.state}
                    </p>
                    <p className="mt-0.5 text-ice-400">
                      Email: {org.official_email} · Ref: {org.authorization_document_reference}
                    </p>
                    <p className="mt-0.5 text-ice-400">Website: {org.official_website}</p>
                  </div>
                  <span className="rounded border border-cyan-500/35 bg-cyan-500/10 px-2 py-0.5 font-mono text-[11px] text-cyan-300">
                    {org.verification_status}
                  </span>
                </div>

                {org.verification_status === 'pending_review' && (
                  <div className="mt-3 flex flex-wrap items-center gap-2">
                    <input
                      className={`${inputClass} max-w-sm`}
                      placeholder="Review note / rejection reason"
                      value={reasonByOrg[org.id] || ''}
                      onChange={(e) => setReasonByOrg((p) => ({ ...p, [org.id]: e.target.value }))}
                    />
                    <button type="button" className={primaryBtnClass} onClick={() => decide(org.id, 'approve')}>
                      Approve (pilot)
                    </button>
                    <button type="button" className={secondaryBtnClass} onClick={() => decide(org.id, 'reject')}>
                      Reject
                    </button>
                  </div>
                )}

                {org.verification_status === 'verified' && (
                  <div className="mt-3 space-y-3 border-t border-ocean-700/60 pt-3">
                    <div className="flex flex-wrap items-center gap-2">
                      <input
                        className={`${inputClass} max-w-[180px]`}
                        placeholder="Admin full name"
                        value={inviteByOrg[org.id]?.full_name || ''}
                        onChange={(e) =>
                          setInviteByOrg((p) => ({ ...p, [org.id]: { ...p[org.id], full_name: e.target.value } }))
                        }
                      />
                      <input
                        className={`${inputClass} max-w-[220px]`}
                        type="email"
                        placeholder="Admin official email"
                        value={inviteByOrg[org.id]?.email || ''}
                        onChange={(e) =>
                          setInviteByOrg((p) => ({ ...p, [org.id]: { ...p[org.id], email: e.target.value } }))
                        }
                      />
                      <button type="button" className={secondaryBtnClass} onClick={() => inviteAdmin(org)}>
                        Invite org admin
                      </button>
                    </div>
                    <div className="space-y-2 rounded-lg border border-ocean-700 bg-ocean-900/60 p-3">
                      <div className="flex flex-wrap items-center justify-between gap-2">
                        <span className="font-medium text-ice-200">GeoJSON Jurisdiction Boundary</span>
                        <span
                          className={`rounded border px-2 py-0.5 font-mono text-[10px] ${
                            org.jurisdiction_verified
                              ? 'border-emerald-500/40 bg-emerald-500/10 text-emerald-200'
                              : 'border-amber-500/40 bg-amber-500/10 text-amber-200'
                          }`}
                        >
                          {org.jurisdiction
                            ? org.jurisdiction_verified
                              ? 'verified'
                              : 'unverified boundary'
                            : 'not configured'}
                        </span>
                      </div>
                      <input
                        className={inputClass}
                        placeholder="Source note / reference document"
                        value={geoNoteByOrg[org.id] ?? org.jurisdiction_source_note ?? ''}
                        onChange={(e) => setGeoNoteByOrg((p) => ({ ...p, [org.id]: e.target.value }))}
                      />
                      <textarea
                        className={`${inputClass} min-h-[100px] font-mono text-[11px]`}
                        placeholder='{"type":"Polygon","coordinates":[[[73.7,15.3],[74.0,15.3],[74.0,15.6],[73.7,15.6],[73.7,15.3]]]}'
                        value={geoByOrg[org.id] || ''}
                        onChange={(e) => setGeoByOrg((p) => ({ ...p, [org.id]: e.target.value }))}
                      />
                      <button type="button" className={secondaryBtnClass} onClick={() => saveJurisdiction(org)}>
                        Verify &amp; save GeoJSON boundary
                      </button>
                    </div>
                  </div>
                )}
              </div>
            ))}
          </div>
        )}
      </section>

      <section className={sectionClass}>
        <h2 className="text-base font-semibold text-ice-100">
          Manual Incident Routing Queue ({unroutedIncidents.length})
        </h2>
        <p className="mt-1 text-xs text-ice-400">
          Incidents that did not match a single verified GeoJSON jurisdiction polygon require explicit manual routing.
        </p>
        {unroutedIncidents.length === 0 ? (
          <p className="mt-3 text-xs text-ice-400">No unrouted incidents waiting for manual assignment.</p>
        ) : (
          <ul className="mt-3 space-y-3 text-xs">
            {unroutedIncidents.map((inc) => (
              <li key={inc.id} className="rounded-lg border border-ocean-700 bg-ocean-950/60 p-3 space-y-2">
                <div>
                  <p className="font-semibold text-ice-100">{inc.title}</p>
                  <p className="font-mono text-[10px] text-ice-400">
                    {inc.id} · {inc.category_label || inc.category} · {inc.location?.district || '—'}, {inc.location?.state || '—'}
                  </p>
                </div>
                <div className="flex flex-wrap items-center gap-2">
                  <select
                    className={`${inputClass} max-w-[240px]`}
                    value={routeTargetByInc[inc.id] || ''}
                    onChange={(e) => setRouteTargetByInc((p) => ({ ...p, [inc.id]: e.target.value }))}
                  >
                    <option value="">Select verified organization…</option>
                    {verifiedOrgs.map((vo) => (
                      <option key={vo.id} value={vo.id}>
                        {vo.department_name} ({vo.district}, {vo.state})
                      </option>
                    ))}
                  </select>
                  <input
                    className={`${inputClass} max-w-xs`}
                    placeholder="Routing reason (min 4 chars)"
                    value={routeReasonByInc[inc.id] || ''}
                    onChange={(e) => setRouteReasonByInc((p) => ({ ...p, [inc.id]: e.target.value }))}
                  />
                  <button type="button" className={primaryBtnClass} onClick={() => routeIncident(inc)}>
                    Route incident
                  </button>
                </div>
              </li>
            ))}
          </ul>
        )}
      </section>

      <section className={sectionClass}>
        <h2 className="text-base font-semibold text-ice-100">Recent Audit Log ({auditLogs.length})</h2>
        {auditLogs.length === 0 ? (
          <p className="mt-3 text-xs text-ice-400">No audit entries yet.</p>
        ) : (
          <ul className="mt-3 divide-y divide-ocean-700/70 font-mono text-[11px] text-ice-300">
            {auditLogs.map((entry) => (
              <li key={entry.id} className="flex flex-wrap items-center justify-between gap-2 py-2">
                <span>
                  <span className="text-cyan-300">{entry.action}</span>
                  {entry.target_id ? ` · target=${entry.target_id}` : ''}
                  {entry.role ? ` · role=${entry.role}` : ''}
                </span>
                <span className="text-ice-400">{entry.created_at}</span>
              </li>
            ))}
          </ul>
        )}
      </section>
    </div>
  );
}

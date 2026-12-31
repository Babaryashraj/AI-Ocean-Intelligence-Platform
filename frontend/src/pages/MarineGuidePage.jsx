import { useCallback, useEffect, useState } from 'react';
import {
  AlertTriangle,
  Bot,
  History,
  MapPin,
  MessageSquarePlus,
  Send,
  ShieldCheck,
  Trash2,
} from 'lucide-react';
import { useIdentity } from '../identity/IdentityContext.jsx';
import { marineGuideService, portalService } from '../services/index.js';
import { usePageMeta } from '../hooks/index.js';
import {
  Badge,
  Button,
  Card,
  CardHeader,
  EmptyState,
  ErrorState,
  Input,
  PageHeader,
  Select,
} from '../components/ui/index.js';

const TOPICS = [
  { value: 'general', label: 'General marine guidance' },
  { value: 'marine_debris', label: 'Marine debris (Module 1)' },
  { value: 'oil_spill', label: 'Oil spill reporting (Module 2)' },
  { value: 'hab', label: 'Harmful algal blooms (Module 3)' },
  { value: 'coral_reef', label: 'Coral reefs (Module 4)' },
  { value: 'coral_bleaching', label: 'Coral bleaching vs disease (Module 5)' },
  { value: 'marine_animals', label: 'Marine animals (Module 10)' },
  { value: 'weather', label: 'Weather & cyclone awareness (Module 6)' },
  { value: 'reporting', label: 'Incident submission & authorities' },
];

export default function MarineGuidePage() {
  usePageMeta('MarineGuide AI');
  const { session, user, isAuthenticated } = useIdentity();
  const token = session?.access_token || null;

  const [health, setHealth] = useState(null);
  const [healthError, setHealthError] = useState(null);
  const [conversations, setConversations] = useState([]);
  const [activeConversationId, setActiveConversationId] = useState(null);
  const [messages, setMessages] = useState([]);

  const [ownedIncidents, setOwnedIncidents] = useState([]);
  const [ownedReports, setOwnedReports] = useState([]);

  const [topic, setTopic] = useState('general');
  const [message, setMessage] = useState('');
  const [latitude, setLatitude] = useState('');
  const [longitude, setLongitude] = useState('');
  const [stateName, setStateName] = useState('');
  const [districtName, setDistrictName] = useState('');
  const [selectedIncidentId, setSelectedIncidentId] = useState('');
  const [selectedReportId, setSelectedReportId] = useState('');

  const [sending, setSending] = useState(false);
  const [chatError, setChatError] = useState(null);
  const [lastMeta, setLastMeta] = useState(null);

  const loadHealth = useCallback(async () => {
    try {
      setHealthError(null);
      const res = await marineGuideService.getHealth();
      setHealth(res);
    } catch (err) {
      setHealthError(err?.message || 'Could not reach MarineGuide health endpoint.');
    }
  }, []);

  const loadConversations = useCallback(async () => {
    if (!token) {
      setConversations([]);
      return;
    }
    try {
      const res = await marineGuideService.listConversations(token);
      setConversations(res.conversations || []);
    } catch {
      setConversations([]);
    }
  }, [token]);

  const loadOwnedContext = useCallback(async () => {
    if (!token) {
      setOwnedIncidents([]);
      setOwnedReports([]);
      return;
    }
    try {
      const [incRes, repRes] = await Promise.all([
        portalService.listIncidents(token).catch(() => ({ incidents: [] })),
        portalService.listReports(token).catch(() => ({ reports: [] })),
      ]);
      setOwnedIncidents(incRes.incidents || []);
      setOwnedReports(repRes.reports || []);
    } catch {
      setOwnedIncidents([]);
      setOwnedReports([]);
    }
  }, [token]);

  useEffect(() => {
    loadHealth();
  }, [loadHealth]);

  useEffect(() => {
    loadConversations();
    loadOwnedContext();
  }, [loadConversations, loadOwnedContext]);

  const handleNewChat = () => {
    setActiveConversationId(null);
    setMessages([]);
    setChatError(null);
    setLastMeta(null);
  };

  const handleOpenConversation = async (convId) => {
    if (!token) return;
    setChatError(null);
    try {
      const conv = await marineGuideService.getConversation(convId, token);
      setActiveConversationId(conv.id);
      setTopic(conv.topic || 'general');
      setMessages(conv.messages || []);
    } catch (err) {
      setChatError(err?.message || 'Failed to load conversation.');
    }
  };

  const handleDeleteConversation = async (convId) => {
    if (!token) return;
    try {
      await marineGuideService.deleteConversation(convId, token);
      if (activeConversationId === convId) handleNewChat();
      await loadConversations();
    } catch (err) {
      setChatError(err?.message || 'Failed to delete conversation.');
    }
  };

  const handleSend = async (e) => {
    e.preventDefault();
    const trimmed = message.trim();
    if (trimmed.length < 2 || sending) return;
    setSending(true);
    setChatError(null);

    const payload = {
      message: trimmed,
      conversation_id: activeConversationId || undefined,
      topic,
    };
    if (latitude.trim() !== '' && longitude.trim() !== '') {
      payload.latitude = Number(latitude);
      payload.longitude = Number(longitude);
    }
    if (stateName.trim()) payload.state = stateName.trim();
    if (districtName.trim()) payload.district = districtName.trim();
    if (selectedIncidentId && token) payload.incident_id = selectedIncidentId;
    if (selectedReportId && token) payload.report_id = selectedReportId;

    try {
      const res = await marineGuideService.chat(payload, token);
      setActiveConversationId(res.conversation_id);
      setLastMeta(res.provider_meta || null);
      const nowIso = new Date().toISOString();
      setMessages((prev) => [
        ...prev,
        { role: 'user', content: trimmed, created_at: nowIso },
        {
          role: 'assistant',
          content: res.reply?.answer || '',
          disclaimer: res.reply?.disclaimer,
          grounding_sources: res.reply?.grounding_sources || [],
          recommended_steps: res.reply?.recommended_steps || [],
          safety_escalation: res.reply?.safety_escalation,
          uncertainty_note: res.reply?.uncertainty_note,
          created_at: nowIso,
        },
      ]);
      setMessage('');
      if (token) await loadConversations();
    } catch (err) {
      setChatError(err?.message || 'MarineGuide request failed.');
    } finally {
      setSending(false);
    }
  };

  const isConfigured = Boolean(health?.api_key_configured);

  return (
    <div className="space-y-5">
      <PageHeader
        category="Environmental Intelligence"
        title="MarineGuide AI"
        description="Grounded marine-domain assistant powered by the backend Gemini integration. PII is redacted before provider calls; official contacts, boundaries, and diagnoses are never fabricated."
        statusBadge={
          <Badge variant={isConfigured ? 'teal' : 'amber'}>
            {health ? (isConfigured ? `Gemini Configured (${health.model})` : 'Credentials Required') : 'Checking…'}
          </Badge>
        }
        actions={
          <Button variant="secondary" size="sm" icon={MessageSquarePlus} onClick={handleNewChat}>
            New Chat
          </Button>
        }
      />

      {healthError ? (
        <ErrorState
          title="MarineGuide health check failed"
          message={healthError}
          onRetry={loadHealth}
          compact
        />
      ) : null}

      {health && !isConfigured ? (
        <div className="flex items-start gap-2.5 rounded-md border border-amber-500/35 bg-amber-500/10 px-4 py-3 text-xs text-amber-100">
          <AlertTriangle className="mt-0.5 h-4 w-4 shrink-0 text-amber-400" aria-hidden="true" />
          <div className="space-y-1">
            <div className="font-semibold text-amber-200">Live generation requires GEMINI_API_KEY</div>
            <p className="leading-relaxed text-amber-100/90">
              No <code className="font-mono">GEMINI_API_KEY</code> is configured on the FastAPI backend. Sending a
              message will honestly return HTTP 503 instead of simulated responses. Persistence mode:{' '}
              <code className="font-mono">{health.persistence_mode}</code>.
            </p>
          </div>
        </div>
      ) : null}

      <div className="grid grid-cols-1 gap-5 xl:grid-cols-12">
        {/* Left Sidebar: Saved Conversations & Grounding Context */}
        <div className="space-y-4 xl:col-span-4">
          <Card className="space-y-3.5">
            <CardHeader
              title="Grounding Context"
              subtitle="Optional location & owned record context"
              icon={MapPin}
            />
            <Select
              id="guide-topic"
              label="Topic Focus"
              value={topic}
              onChange={(e) => setTopic(e.target.value)}
              options={TOPICS}
            />
            <div className="grid grid-cols-2 gap-2.5">
              <Input
                id="guide-lat"
                label="Latitude (WGS84)"
                type="number"
                step="any"
                min="-90"
                max="90"
                placeholder="e.g. 19.076"
                value={latitude}
                onChange={(e) => setLatitude(e.target.value)}
              />
              <Input
                id="guide-lon"
                label="Longitude (WGS84)"
                type="number"
                step="any"
                min="-180"
                max="180"
                placeholder="e.g. 72.877"
                value={longitude}
                onChange={(e) => setLongitude(e.target.value)}
              />
            </div>
            <div className="grid grid-cols-2 gap-2.5">
              <Input
                id="guide-state"
                label="State (unverified)"
                placeholder="e.g. Maharashtra"
                value={stateName}
                onChange={(e) => setStateName(e.target.value)}
              />
              <Input
                id="guide-district"
                label="District (optional)"
                placeholder="e.g. Mumbai"
                value={districtName}
                onChange={(e) => setDistrictName(e.target.value)}
              />
            </div>

            {isAuthenticated ? (
              <div className="space-y-2.5 border-t border-ocean-700/70 pt-3">
                <Select
                  id="guide-incident"
                  label="My Incident Status (owner-only)"
                  value={selectedIncidentId}
                  onChange={(e) => setSelectedIncidentId(e.target.value)}
                  options={[
                    { value: '', label: 'None selected' },
                    ...ownedIncidents.map((inc) => ({
                      value: inc.id,
                      label: `${inc.title} (${inc.state})`,
                    })),
                  ]}
                />
                <Select
                  id="guide-report"
                  label="My Report Status (owner-only)"
                  value={selectedReportId}
                  onChange={(e) => setSelectedReportId(e.target.value)}
                  options={[
                    { value: '', label: 'None selected' },
                    ...ownedReports.map((rep) => ({
                      value: rep.id,
                      label: `Report v${rep.version || 1} — ${rep.state || 'draft'}`,
                    })),
                  ]}
                />
              </div>
            ) : (
              <div className="rounded-md border border-ocean-700 bg-ocean-900/70 px-3 py-2 text-[11px] text-ice-300">
                Sign in to save conversation history and ask about the status of your own incidents or reports.
              </div>
            )}
          </Card>

          <Card className="space-y-3">
            <CardHeader
              title="Conversation History"
              subtitle={isAuthenticated ? `Signed in as ${user?.email || 'account'}` : 'Sign in to persist chats'}
              icon={History}
            />
            {!isAuthenticated ? (
              <EmptyState
                icon={History}
                title="Guest session"
                description="Guest chat messages are not listed here. Sign in to manage saved MarineGuide conversations."
                compact
              />
            ) : conversations.length === 0 ? (
              <EmptyState
                icon={Bot}
                title="No saved conversations"
                description="Start a MarineGuide question to create a conversation thread."
                compact
              />
            ) : (
              <ul className="space-y-2">
                {conversations.map((conv) => (
                  <li
                    key={conv.id}
                    className={`flex items-center justify-between gap-2 rounded-md border px-2.5 py-2 text-xs transition-colors ${
                      activeConversationId === conv.id
                        ? 'border-cyan-500/60 bg-cyan-500/10 text-ice-100'
                        : 'border-ocean-700 bg-ocean-900/60 text-ice-300 hover:border-ocean-600'
                    }`}
                  >
                    <button
                      type="button"
                      onClick={() => handleOpenConversation(conv.id)}
                      className="min-w-0 flex-1 text-left"
                    >
                      <div className="truncate font-medium">{conv.title || 'MarineGuide chat'}</div>
                      <div className="font-mono text-[10px] text-ice-400">
                        {conv.message_count} msgs · {String(conv.updated_at || '').slice(0, 10)}
                      </div>
                    </button>
                    <button
                      type="button"
                      aria-label={`Delete conversation ${conv.title || conv.id}`}
                      onClick={() => handleDeleteConversation(conv.id)}
                      className="rounded p-1 text-ice-400 hover:bg-red-500/15 hover:text-red-300"
                    >
                      <Trash2 className="h-3.5 w-3.5" />
                    </button>
                  </li>
                ))}
              </ul>
            )}
          </Card>
        </div>

        {/* Right Main Panel: Chat Stream */}
        <Card className="flex min-h-[560px] flex-col justify-between gap-4 xl:col-span-8">
          <div className="space-y-4">
            <CardHeader
              title="Guided Conversation"
              subtitle="AI-generated guidance is always separated from verified platform/official data"
              icon={Bot}
              action={
                lastMeta ? (
                  <span className="font-mono text-[10px] text-ice-400">
                    {lastMeta.model} · {lastMeta.duration_ms} ms
                  </span>
                ) : null
              }
            />

            <div className="flex items-start gap-2 rounded-md border border-cyan-500/25 bg-cyan-500/5 px-3 py-2 text-[11px] text-ice-300">
              <ShieldCheck className="mt-0.5 h-3.5 w-3.5 shrink-0 text-cyan-400" aria-hidden="true" />
              <span>
                Active guardrails: PII (email/phone) redacted before Gemini requests · Module 5 coral bleaching is NOT
                general coral disease detection · Module 10 covers 29 deep-sea benthic classes only.
              </span>
            </div>

            {messages.length === 0 ? (
              <EmptyState
                icon={Bot}
                title="Ask MarineGuide AI"
                description="Ask about marine debris evidence capture, oil spill reporting safety, harmful algal blooms, coral bleaching limitations, cyclone readiness, or how to route an incident."
              />
            ) : (
              <div className="max-h-[430px] space-y-3.5 overflow-y-auto pr-1">
                {messages.map((msg, idx) => (
                  <div
                    key={`${msg.role}-${idx}-${msg.created_at || ''}`}
                    className={`rounded-md border p-3.5 text-xs leading-relaxed ${
                      msg.role === 'user'
                        ? 'ml-8 border-ocean-600 bg-ocean-800/80 text-ice-100'
                        : 'mr-4 border-cyan-500/30 bg-ocean-900/90 text-ice-200'
                    }`}
                  >
                    <div className="mb-1.5 flex items-center justify-between gap-2">
                      <span className="font-mono text-[10px] font-semibold tracking-wider text-cyan-300 uppercase">
                        {msg.role === 'user' ? 'You' : 'MarineGuide AI (AI-Generated)'}
                      </span>
                      {msg.created_at ? (
                        <span className="font-mono text-[10px] text-ice-400">
                          {String(msg.created_at).slice(11, 19)} UTC
                        </span>
                      ) : null}
                    </div>
                    <p className="whitespace-pre-wrap">{msg.content}</p>

                    {msg.role === 'assistant' && msg.safety_escalation ? (
                      <div className="mt-2.5 flex items-start gap-2 rounded border border-red-500/40 bg-red-500/10 px-2.5 py-2 text-[11px] text-red-200">
                        <AlertTriangle className="mt-0.5 h-3.5 w-3.5 shrink-0 text-red-400" />
                        <span>{msg.safety_escalation}</span>
                      </div>
                    ) : null}

                    {msg.role === 'assistant' && (msg.recommended_steps || []).length > 0 ? (
                      <div className="mt-2.5">
                        <div className="text-[10px] font-semibold tracking-wider text-ice-400 uppercase">
                          Recommended Steps
                        </div>
                        <ul className="mt-1 list-disc space-y-0.5 pl-4 text-ice-200">
                          {msg.recommended_steps.map((step, sIdx) => (
                            <li key={sIdx}>{step}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}

                    {msg.role === 'assistant' && (msg.grounding_sources || []).length > 0 ? (
                      <div className="mt-2.5 flex flex-wrap gap-1.5">
                        {msg.grounding_sources.map((src, gIdx) => (
                          <span
                            key={gIdx}
                            className="rounded border border-ocean-600 bg-ocean-950 px-2 py-0.5 font-mono text-[10px] text-ice-300"
                          >
                            {src}
                          </span>
                        ))}
                      </div>
                    ) : null}

                    {msg.role === 'assistant' && msg.uncertainty_note ? (
                      <p className="mt-2 text-[11px] text-amber-200/90">Uncertainty: {msg.uncertainty_note}</p>
                    ) : null}

                    {msg.role === 'assistant' && msg.disclaimer ? (
                      <p className="mt-2 border-t border-ocean-700/70 pt-1.5 text-[10px] text-ice-400">
                        {msg.disclaimer}
                      </p>
                    ) : null}
                  </div>
                ))}
              </div>
            )}
          </div>

          <form onSubmit={handleSend} className="space-y-2.5 border-t border-ocean-700/70 pt-3.5">
            {chatError ? (
              <p role="alert" className="rounded border border-red-500/40 bg-red-500/10 px-3 py-2 text-xs text-red-200">
                {chatError}
              </p>
            ) : null}
            <div className="flex flex-col gap-2 sm:flex-row">
              <textarea
                rows={2}
                value={message}
                onChange={(e) => setMessage(e.target.value)}
                placeholder="Ask about marine debris, oil spills, HAB, coral bleaching, cyclone readiness, or reporting…"
                className="flex-1 rounded-md border border-ocean-600 bg-ocean-950 px-3 py-2 text-xs text-ice-100 placeholder:text-ice-400 focus:border-cyan-400 focus:outline-none"
              />
              <Button
                type="submit"
                variant="primary"
                icon={Send}
                disabled={sending || message.trim().length < 2}
                className="sm:self-end"
              >
                {sending ? 'Sending…' : 'Send'}
              </Button>
            </div>
          </form>
        </Card>
      </div>
    </div>
  );
}

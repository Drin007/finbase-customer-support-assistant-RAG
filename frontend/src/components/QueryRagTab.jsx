import { useEffect, useId, useRef, useState } from 'react';
import {
  ArrowRight,
  Bot,
  CheckCircle2,
  FileText,
  Info,
  PanelLeftClose,
  PanelLeftOpen,
  RotateCcw,
  Send,
  ShieldAlert,
  Sparkles,
  User,
} from 'lucide-react';
import { api } from '../services/api';

const SUGGESTED_QUESTIONS = [
  { label: 'Senior Citizen FD Rate', text: 'What is the FD interest rate for senior citizens on a 1-year tenure?' },
  { label: 'UPI Reversal & PIN Limit', text: 'What happens when a UPI payment fails after money is debited, and what is the PIN reset limit?' },
  { label: 'Loan Foreclosure Fee', text: 'What is the foreclosure charge if I close my personal loan in 18 months vs after 24 months?' },
  { label: 'Credit Card Markup', text: 'Compare the annual fees and foreign currency markup across FinBase Neo, Luxe, and Metal credit cards.' },
  { label: 'Video KYC Rules', text: 'What documents and conditions are required for Video KYC?' },
  { label: 'Out-of-Scope Test', text: 'Does FinBase offer a 30-year home loan?' },
];

export default function QueryRagTab({
  categories,
  personas,
  complianceProfiles,
  akmStatus,
  currentUser,
  onGoToApiKeys,
  onOpenAuth,
}) {
  const [sessionId, setSessionId] = useState(() => `session_${Date.now().toString(36)}`);
  const [categoryScope, setCategoryScope] = useState('all_public');
  const [userRole, setUserRole] = useState('admin');
  const [personaId, setPersonaId] = useState('');
  const [complianceId, setComplianceId] = useState('');
  const [provider, setProvider] = useState('');
  const [model, setModel] = useState('');
  const [models, setModels] = useState([]);
  const [modelsLoading, setModelsLoading] = useState(false);

  const [question, setQuestion] = useState('');
  const [messages, setMessages] = useState([]);
  const [loading, setLoading] = useState(false);
  const [error, setError] = useState('');
  const [showControls, setShowControls] = useState(true);

  const bottomRef = useRef(null);
  const catSelId = useId();
  const roleSelId = useId();
  const personaSelId = useId();
  const compSelId = useId();
  const provSelId = useId();
  const modelSelId = useId();
  const inputId = useId();

  const isAdmin = currentUser?.role === 'admin';
  const effectiveRoleLabel = isAdmin ? userRole : currentUser?.role || 'basic (guest)';

  useEffect(() => {
    if (!isAdmin) {
      setUserRole(currentUser?.role || 'basic');
    } else {
      setUserRole('admin');
    }
  }, [currentUser, isAdmin]);

  useEffect(() => {
    if (!provider && akmStatus?.default_provider) {
      setProvider(akmStatus.default_provider);
    } else if (!provider && akmStatus?.providers) {
      if (akmStatus.providers.groq?.configured) setProvider('groq');
      else if (akmStatus.providers.gemini?.configured) setProvider('gemini');
    }
  }, [akmStatus, provider]);

  useEffect(() => {
    if (!provider) {
      setModels([]);
      return;
    }
    let cancelled = false;
    setModelsLoading(true);
    api
      .fetchAkmModels(provider)
      .then((res) => {
        if (cancelled) return;
        const list = res.models || [];
        setModels(list);
        if (list.length && (!model || !list.some((m) => m.id === model))) {
          const def = akmStatus?.default_provider === provider ? akmStatus?.default_model : '';
          setModel(list.some((m) => m.id === def) ? def : list[0].id);
        }
      })
      .catch(() => {
        if (!cancelled) setModels([]);
      })
      .finally(() => {
        if (!cancelled) setModelsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [provider, akmStatus?.default_provider, akmStatus?.default_model]);

  useEffect(() => {
    if (messages.length > 0 || loading) {
      bottomRef.current?.scrollIntoView({ behavior: 'smooth' });
    }
  }, [messages, loading]);

  const handleSend = async (customText) => {
    const q = (customText ?? question).trim();
    if (!q || loading) return;
    setError('');
    if (!customText) setQuestion('');

    const optimisticUser = { id: `u_${Date.now()}`, role: 'user', content: q };
    setMessages((prev) => [...prev, optimisticUser]);
    setLoading(true);

    try {
      const res = await api.queryRag({
        question: q,
        category_scope: categoryScope,
        conversation_id: sessionId,
        persona_id: personaId || null,
        compliance_profile_id: complianceId || null,
        user_role: isAdmin ? userRole : currentUser?.role || 'basic',
        provider: provider || null,
        model: model || null,
      });
      setMessages((prev) => [
        ...prev,
        {
          id: `a_${Date.now()}`,
          role: 'assistant',
          content: res.answer,
          grounded: res.grounded,
          abstained: res.abstained,
          confidence: res.confidence,
          rewritten_query: res.rewritten_query,
          sources: res.sources || [],
          persona: res.persona,
          compliance_profile: res.compliance_profile,
          reasoning_trace: res.reasoning_trace,
          timing_ms: res.timing_ms,
        },
      ]);
    } catch (err) {
      setError(err.message || 'Query failed');
    } finally {
      setLoading(false);
    }
  };

  const handleClear = async () => {
    await api.clearChatHistory(sessionId).catch(() => {});
    setSessionId(`session_${Date.now().toString(36)}`);
    setMessages([]);
    setError('');
  };

  const totalDocs = categories.reduce((acc, c) => acc + (c.doc_count || 0), 0);
  const totalChunks = categories.reduce((acc, c) => acc + (c.chunk_count || 0), 0);

  return (
    <div className={`rag-workspace ${showControls ? '' : 'controls-collapsed'}`}>
      {/* Left Configuration Sidebar */}
      {showControls ? (
      <aside className="card" aria-label="RAG Query Configuration">
        <div className="card-header">
          <h2 className="card-title">
            <Sparkles size={18} style={{ color: 'var(--accent)' }} aria-hidden="true" />
            Query Controls
          </h2>
          <span className="badge badge-teal">{effectiveRoleLabel}</span>
        </div>

        {!akmStatus?.akm_connected ? (
          <div className="alert alert-warn" role="status">
            <div>
              <strong>AKM Key Required</strong>
              <div>Sign in as Admin and configure a Gemini or Groq key in API Keys.</div>
              {isAdmin ? (
                <button
                  type="button"
                  className="btn btn-amber btn-sm"
                  style={{ marginTop: '0.5rem' }}
                  onClick={onGoToApiKeys}
                >
                  Open API Keys (AKM)
                </button>
              ) : (
                <button
                  type="button"
                  className="btn btn-amber btn-sm"
                  style={{ marginTop: '0.5rem' }}
                  onClick={() => onOpenAuth('login')}
                >
                  Admin Sign In
                </button>
              )}
            </div>
          </div>
        ) : null}

        <div className="field">
          <label htmlFor={catSelId}>RAG Category Scope</label>
          <select id={catSelId} value={categoryScope} onChange={(e) => setCategoryScope(e.target.value)}>
            <option value="all_public">All Public Categories (Unified FinBase)</option>
            {isAdmin || currentUser?.role === 'business' ? (
              <option value="all">All Permitted Categories (Public + Private)</option>
            ) : null}
            {categories.map((c) => (
              <option key={c.id} value={c.id}>
                {c.name} [{c.visibility.toUpperCase()} • {c.doc_count} docs]
              </option>
            ))}
          </select>
        </div>

        {isAdmin ? (
          <div className="field">
            <label htmlFor={roleSelId}>Access Role Simulation (Admin)</label>
            <select id={roleSelId} value={userRole} onChange={(e) => setUserRole(e.target.value)}>
              <option value="admin">Admin (Full Access)</option>
              <option value="business">Business User</option>
              <option value="basic">Basic User</option>
            </select>
          </div>
        ) : null}

        <div className="field">
          <label htmlFor={personaSelId}>Persona Override</label>
          <select id={personaSelId} value={personaId} onChange={(e) => setPersonaId(e.target.value)}>
            <option value="">Auto (Category Default Persona)</option>
            {personas.map((p) => (
              <option key={p.id} value={p.id}>
                {p.name}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor={compSelId}>Compliance Profile</label>
          <select id={compSelId} value={complianceId} onChange={(e) => setComplianceId(e.target.value)}>
            <option value="">Auto (Category Assigned)</option>
            <option value="none">No Compliance Check</option>
            {complianceProfiles.map((cp) => (
              <option key={cp.id} value={cp.id}>
                {cp.name}
              </option>
            ))}
          </select>
        </div>

        <div className="field">
          <label htmlFor={provSelId}>LLM Provider (AKM)</label>
          <select id={provSelId} value={provider} onChange={(e) => { setProvider(e.target.value); setModel(''); }}>
            <option value="">Auto (AKM Default)</option>
            <option value="gemini">Gemini</option>
            <option value="groq">Groq</option>
          </select>
        </div>

        <div className="field" style={{ marginBottom: 0 }}>
          <label htmlFor={modelSelId}>Model (AKM Live Discovery)</label>
          <select
            id={modelSelId}
            value={model}
            onChange={(e) => setModel(e.target.value)}
            disabled={modelsLoading || !models.length}
          >
            {modelsLoading ? (
              <option value="">Loading models from AKM...</option>
            ) : models.length ? (
              models.map((m) => (
                <option key={m.id} value={m.id}>
                  {m.display_name || m.id}
                </option>
              ))
            ) : (
              <option value="">No models loaded</option>
            )}
          </select>
        </div>
      </aside>
      ) : null}

      {/* Main Conversational RAG Studio */}
      <section className="card chat-panel" aria-label="Query with RAG Conversation">
        <div className="card-header">
          <div>
            <h2 className="card-title">
              <Bot size={19} style={{ color: 'var(--teal)' }} aria-hidden="true" />
              FinBase Support &amp; Reasoning Assistant
            </h2>
            <p className="brand-subtitle">
              Hybrid Dense + BM25 Retrieval • LangChain Orchestration • Numerical Audit &amp; Citations
            </p>
          </div>
          <div className="btn-row">
            <button
              type="button"
              className="btn btn-outline btn-sm"
              onClick={() => setShowControls((v) => !v)}
              aria-pressed={!showControls}
            >
              {showControls ? <PanelLeftClose size={14} aria-hidden="true" /> : <PanelLeftOpen size={14} aria-hidden="true" />}
              {showControls ? 'Expand Assistant' : 'Show Controls'}
            </button>
            <button type="button" className="btn btn-outline btn-sm" onClick={handleClear}>
              <RotateCcw size={14} aria-hidden="true" />
              New Conversation
            </button>
          </div>
        </div>

        {error ? (
          <div className="alert alert-error" role="alert">
            <span>{error}</span>
            <button type="button" className="btn btn-outline btn-sm" onClick={() => setError('')}>
              Dismiss
            </button>
          </div>
        ) : null}

        <div className="chat-messages">
          {messages.length === 0 ? (
            <div className="rag-hero">
              <div className="eyebrow-pill">
                <Sparkles size={12} aria-hidden="true" />
                Grounded FinTech Intelligence
              </div>
              <h3 className="editorial-title">
                Financial clarity <em>grounded</em> in verified policy.
              </h3>

              <div className="hero-metrics-inline">
                <span><strong>{categories.length}</strong> Categories ({totalDocs} docs)</span>
                <span><strong>{totalChunks}</strong> Hybrid Chunks</span>
                <span><strong>Zero</strong> Hallucination Gate</span>
              </div>

              <div className="prompt-pills-row">
                {SUGGESTED_QUESTIONS.map((sq) => (
                  <button
                    key={sq.label}
                    type="button"
                    className="prompt-pill-btn"
                    title={sq.text}
                    onClick={() => handleSend(sq.text)}
                  >
                    <span>{sq.label}</span>
                    <ArrowRight size={13} style={{ color: 'var(--accent)' }} aria-hidden="true" />
                  </button>
                ))}
              </div>
            </div>
          ) : null}

          {messages.map((m) => (
            <div
              key={m.id}
              className={`msg-bubble ${m.role === 'user' ? 'msg-user' : 'msg-assistant'}`}
            >
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.45rem', marginBottom: '0.45rem', fontSize: '0.78rem', fontWeight: 700, flexWrap: 'wrap' }}>
                {m.role === 'user' ? (
                  <>
                    <User size={14} aria-hidden="true" />
                    <span>{currentUser ? currentUser.full_name || currentUser.username : 'Customer / Guest'}</span>
                  </>
                ) : (
                  <>
                    <Bot size={14} style={{ color: 'var(--teal)' }} aria-hidden="true" />
                    <span>FinBase Assistant</span>
                    {m.grounded ? (
                      <span className="badge badge-green">
                        <CheckCircle2 size={12} aria-hidden="true" /> Grounded ({Math.round((m.confidence || 0) * 100)}%)
                      </span>
                    ) : (
                      <span className="badge badge-amber">
                        <ShieldAlert size={12} aria-hidden="true" /> Abstained / Insufficient Context
                      </span>
                    )}
                    {m.persona ? <span className="badge badge-purple">{m.persona.name}</span> : null}
                    {m.compliance_profile ? <span className="badge badge-blue">{m.compliance_profile.name}</span> : null}
                    {m.timing_ms ? <span className="badge badge-slate">{m.timing_ms.total} ms</span> : null}
                  </>
                )}
              </div>

              <div>{m.content}</div>

              {m.sources && m.sources.length > 0 ? (
                <div style={{ marginTop: '0.9rem' }}>
                  <div style={{ fontSize: '0.78rem', fontWeight: 700, color: 'var(--text-muted)', marginBottom: '0.45rem' }}>
                    Verified Source Citations ({m.sources.length}):
                  </div>
                  <div className="citation-grid">
                    {m.sources.map((src, idx) => (
                      <div key={idx} className="citation-card">
                        <div style={{ display: 'flex', justifyContent: 'space-between', gap: '0.4rem', fontWeight: 700 }}>
                          <span style={{ display: 'inline-flex', alignItems: 'center', gap: '0.3rem' }}>
                            <FileText size={13} style={{ color: 'var(--teal)' }} aria-hidden="true" />
                            {src.document}
                          </span>
                          <span className="badge badge-slate">p.{src.page}</span>
                        </div>
                        <div style={{ color: 'var(--accent)', fontWeight: 600, marginTop: '0.2rem' }}>
                          {src.section}
                        </div>
                        <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.3rem', marginTop: '0.35rem' }}>
                          <span className="badge badge-purple">{src.content_markings}</span>
                          {src.source_type === 'qa_correction' ? (
                            <span className="badge badge-green">Verified QA Override</span>
                          ) : null}
                          <span className="badge badge-teal">Score: {src.relevance_score}</span>
                        </div>
                        <p style={{ margin: '0.35rem 0 0', color: 'var(--text-soft)', fontSize: '0.76rem' }}>
                          {src.snippet?.slice(0, 180)}...
                        </p>
                      </div>
                    ))}
                  </div>
                </div>
              ) : null}

              {m.reasoning_trace ? (
                <details className="trace-details">
                  <summary>
                    <Info size={13} style={{ verticalAlign: 'middle', marginRight: '0.3rem' }} aria-hidden="true" />
                    Reasoning &amp; Orchestration Trace ({m.reasoning_trace.gate_decision})
                  </summary>
                  <div style={{ marginTop: '0.5rem', display: 'grid', gap: '0.35rem' }}>
                    {m.reasoning_trace.rewritten_query ? (
                      <div><strong>Rewritten Follow-up Query:</strong> {m.reasoning_trace.rewritten_query}</div>
                    ) : null}
                    <div>
                      <strong>Provider / Model:</strong> {m.reasoning_trace.provider} / {m.reasoning_trace.model}
                    </div>
                    <div>
                      <strong>Searched Categories:</strong> {(m.reasoning_trace.searched_categories || []).join(', ') || 'None'}
                    </div>
                    <div>
                      <strong>Max Dense Similarity:</strong> {m.reasoning_trace.max_dense_score} |{' '}
                      <strong>Max Hybrid Score:</strong> {m.reasoning_trace.max_hybrid_score}
                    </div>
                    {m.reasoning_trace.numerical_audit ? (
                      <div>
                        <strong>Numerical Audit:</strong> Checked {(m.reasoning_trace.numerical_audit.checked_tokens || []).join(', ') || 'None'} •{' '}
                        Groundedness: {Math.round((m.reasoning_trace.numerical_audit.numerical_groundedness || 1) * 100)}%
                      </div>
                    ) : null}
                    {m.reasoning_trace.redactions_applied?.length ? (
                      <div>
                        <strong>Compliance Redactions Applied:</strong> {m.reasoning_trace.redactions_applied.join(', ')}
                      </div>
                    ) : null}
                    {m.reasoning_trace.reasoning_steps?.length ? (
                      <div>
                        <strong>Reasoning Steps:</strong>
                        <ul style={{ margin: '0.2rem 0 0 1.2rem', padding: 0 }}>
                          {m.reasoning_trace.reasoning_steps.map((s, i) => (
                            <li key={i}>{s}</li>
                          ))}
                        </ul>
                      </div>
                    ) : null}
                  </div>
                </details>
              ) : null}
            </div>
          ))}

          {loading ? (
            <div className="msg-bubble msg-assistant" role="status" aria-live="polite">
              Retrieving chunks, verifying numerical grounding, and synthesizing grounded response...
            </div>
          ) : null}
          <div ref={bottomRef} />
        </div>

        <form
          onSubmit={(e) => {
            e.preventDefault();
            handleSend();
          }}
          style={{ display: 'flex', gap: '0.65rem', paddingTop: '0.85rem', borderTop: '1px solid var(--border)' }}
        >
          <label htmlFor={inputId} className="visually-hidden">
            Ask a question to the RAG knowledge base
          </label>
          <input
            id={inputId}
            type="text"
            placeholder="Ask a financial or policy question (or follow up on the previous answer)..."
            value={question}
            onChange={(e) => setQuestion(e.target.value)}
            onKeyDown={(e) => {
              if (e.key === 'Enter' && !e.shiftKey && !e.nativeEvent.isComposing) {
                e.preventDefault();
                handleSend();
              }
            }}
          />
          <button type="submit" className="btn btn-primary" disabled={loading || !question.trim()}>
            <Send size={16} aria-hidden="true" />
            Ask RAG
          </button>
        </form>
      </section>
    </div>
  );
}

import { useEffect, useId, useRef, useState } from 'react';
import {
  BookOpen,
  CheckCircle2,
  FileCheck,
  FileText,
  Play,
  Plus,
  RefreshCw,
  Trash2,
  UploadCloud,
} from 'lucide-react';
import { api } from '../services/api';
import ModalDialog from './ModalDialog';

export default function QaVerifierTab({
  categories,
  akmStatus,
  initialCategoryId,
  onRefreshCategories,
  onGoToApiKeys,
}) {
  const [provider, setProvider] = useState('groq');
  const [models, setModels] = useState([]);
  const [modelsLoading, setModelsLoading] = useState(false);
  const [model, setModel] = useState('');
  const [targetCatId, setTargetCatId] = useState('');
  const [benchmarkCount, setBenchmarkCount] = useState(10);
  const [autoApply, setAutoApply] = useState(true);

  const [catFiles, setCatFiles] = useState([]);
  const [primaryDocId, setPrimaryDocId] = useState('');
  const [qaPairs, setQaPairs] = useState([]);
  const [qaDatasetName, setQaDatasetName] = useState('');

  const [running, setRunning] = useState(false);
  const [latestRun, setLatestRun] = useState(null);
  const [corrections, setCorrections] = useState([]);
  const [msg, setMsg] = useState({ type: '', text: '' });

  // Manual QA Modifier form
  const [modQuestion, setModQuestion] = useState('');
  const [modAnswer, setModAnswer] = useState('');
  const [modSection, setModSection] = useState('');
  const [modNotes, setModNotes] = useState('');
  const [editingId, setEditingId] = useState('');

  // Modals (Screenshot 2 buttons: + Add / Paste Q&As, How to Make?)
  const [pasteModalOpen, setPasteModalOpen] = useState(false);
  const [pasteText, setPasteText] = useState('');
  const [howModalOpen, setHowModalOpen] = useState(false);

  const primaryUploadRef = useRef(null);
  const qaFileInputRef = useRef(null);

  const provId = useId();
  const modelId = useId();
  const keyStatusId = useId();
  const catId = useId();
  const countId = useId();
  const primSelId = useId();

  useEffect(() => {
    if (initialCategoryId) {
      setTargetCatId(initialCategoryId);
    } else if (!targetCatId && categories.length > 0) {
      setTargetCatId(categories[0].id);
    }
  }, [initialCategoryId, categories, targetCatId]);

  useEffect(() => {
    if (akmStatus?.default_provider && !models.length) {
      setProvider(akmStatus.default_provider);
    }
  }, [akmStatus?.default_provider]);

  useEffect(() => {
    if (!provider) return;
    let cancelled = false;
    setModelsLoading(true);
    api
      .fetchAkmModels(provider)
      .then((res) => {
        if (cancelled) return;
        const list = res.models || [];
        setModels(list);
        if (list.length) {
          const def = akmStatus?.default_provider === provider ? akmStatus?.default_model : '';
          setModel(list.some((m) => m.id === def) ? def : list[0].id);
        } else {
          setModel('');
        }
      })
      .catch(() => {
        if (!cancelled) {
          setModels([]);
          setModel('');
        }
      })
      .finally(() => {
        if (!cancelled) setModelsLoading(false);
      });
    return () => {
      cancelled = true;
    };
  }, [provider, akmStatus?.providers?.gemini?.configured, akmStatus?.providers?.groq?.configured]);

  const loadCategoryDetails = async (cid) => {
    if (!cid) return;
    try {
      const [filesRes, corrRes, runsRes] = await Promise.all([
        api.listCategoryFiles(cid),
        api.listQaCorrections(cid),
        api.listQaRuns(cid),
      ]);
      setCatFiles(filesRes.files || []);
      setPrimaryDocId((filesRes.files && filesRes.files[0]?.id) || '');
      setCorrections(corrRes.corrections || []);
      setLatestRun((runsRes.runs && runsRes.runs[0]) || null);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadCategoryDetails(targetCatId);
  }, [targetCatId]);

  const handleUploadPrimaryDoc = async (file) => {
    if (!file || !targetCatId) return;
    const fd = new FormData();
    fd.append('category_id', targetCatId);
    fd.append('content_markings', JSON.stringify(['General']));
    fd.append('files', file);
    setMsg({ type: '', text: '' });
    try {
      const res = await api.uploadDocuments(fd);
      const uploaded = res.uploaded_documents?.[0];
      await onRefreshCategories();
      await loadCategoryDetails(targetCatId);
      if (uploaded) setPrimaryDocId(uploaded.id);
      setMsg({ type: 'success', text: `Uploaded primary document "${file.name}" and updated index.` });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleQaDatasetFile = async (file) => {
    if (!file) return;
    const text = await file.text();
    try {
      const res = await api.parseQaText(text);
      setQaPairs(res.pairs || []);
      setQaDatasetName(`${file.name} (${res.count} pairs)`);
      setMsg({ type: 'success', text: `Loaded ${res.count} pre-made QA pairs from "${file.name}".` });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleParsePastedQas = async () => {
    if (!pasteText.trim()) return;
    try {
      const res = await api.parseQaText(pasteText);
      setQaPairs(res.pairs || []);
      setQaDatasetName(`Pasted QA Dataset (${res.count} pairs)`);
      setPasteModalOpen(false);
      setMsg({ type: 'success', text: `Parsed ${res.count} QA pairs ready for verification & learning.` });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleRunPipeline = async () => {
    if (!targetCatId) return;
    setRunning(true);
    setMsg({ type: '', text: '' });
    try {
      const res = await api.runQaPipeline({
        category_id: targetCatId,
        primary_document_id: primaryDocId || null,
        qa_pairs: qaPairs.length ? qaPairs : null,
        benchmark_count: Number(benchmarkCount),
        provider,
        model: model || null,
        auto_apply_corrections: autoApply,
      });
      setLatestRun(res.run);
      await loadCategoryDetails(targetCatId);
      await onRefreshCategories();
      setMsg({
        type: 'success',
        text: `Pipeline complete! Accuracy: ${res.run.accuracy_before}% → ${res.run.accuracy_after}% (${res.run.corrected_count} auto-learned into index).`,
      });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setRunning(false);
    }
  };

  const handleSaveManualCorrection = async (e) => {
    e.preventDefault();
    if (!targetCatId || !modQuestion.trim() || !modAnswer.trim()) return;
    setMsg({ type: '', text: '' });
    try {
      await api.saveQaCorrection({
        id: editingId || undefined,
        category_id: targetCatId,
        primary_document_id: primaryDocId || null,
        question: modQuestion.trim(),
        expected_answer: modAnswer.trim(),
        section_ref: modSection.trim() || 'Human Verified Correction',
        notes: modNotes.trim(),
        apply_immediately: true,
      });
      setModQuestion('');
      setModAnswer('');
      setModSection('');
      setModNotes('');
      setEditingId('');
      await loadCategoryDetails(targetCatId);
      await onRefreshCategories();
      setMsg({ type: 'success', text: 'Saved human-verified QA correction and immediately indexed it into ChromaDB + BM25!' });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleApplyExisting = async (qaId) => {
    try {
      await api.applyQaCorrection(qaId);
      await loadCategoryDetails(targetCatId);
      await onRefreshCategories();
      setMsg({ type: 'success', text: 'Applied correction to RAG index.' });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleDeleteCorrection = async (qaId) => {
    try {
      await api.deleteQaCorrection(qaId);
      await loadCategoryDetails(targetCatId);
      await onRefreshCategories();
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const provConfigured = !!akmStatus?.providers?.[provider]?.configured;

  return (
    <div>
      {msg.text ? (
        <div className={`alert ${msg.type === 'error' ? 'alert-error' : 'alert-success'}`} role="status">
          <span>{msg.text}</span>
          <button type="button" className="btn btn-outline btn-sm" onClick={() => setMsg({ type: '', text: '' })}>
            Dismiss
          </button>
        </div>
      ) : null}

      {/* Main Automated RAG QA Verifier & Conflict Corrector Card (Screenshot 2) */}
      <section className="card" aria-labelledby="qa-verifier-heading">
        <div className="card-header">
          <h2 id="qa-verifier-heading" className="card-title">
            <FileCheck size={19} aria-hidden="true" />
            Automated RAG QA Verifier &amp; Conflict Corrector
          </h2>
          {provConfigured ? (
            <span className="status-pill connected">
              <span className="status-dot" /> AKM: Active &amp; Connected
            </span>
          ) : (
            <button type="button" className="btn btn-amber btn-sm" onClick={onGoToApiKeys}>
              AKM Key Required ({provider.toUpperCase()})
            </button>
          )}
        </div>

        <div className="form-grid">
          <div className="field">
            <label htmlFor={provId}>AI Evaluator Provider</label>
            <select id={provId} value={provider} onChange={(e) => setProvider(e.target.value)}>
              <option value="groq">Groq</option>
              <option value="gemini">Gemini</option>
            </select>
          </div>

          <div className="field">
            <label htmlFor={modelId}>
              Model <span style={{ color: 'var(--green)' }}>(AKM MCP)</span>
            </label>
            <select
              id={modelId}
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
                <option value="">Add {provider.toUpperCase()} key in AKM...</option>
              )}
            </select>
          </div>

          <div className="field">
            <label htmlFor={keyStatusId}>
              API Key <span className="field-hint">(AKM Auto-fetch)</span>
            </label>
            <input
              id={keyStatusId}
              type="text"
              readOnly
              value={
                provConfigured
                  ? `Auto-fetched via AKM (${akmStatus.providers[provider].masked_key})`
                  : 'Not configured in AKM'
              }
            />
          </div>

          <div className="field">
            <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center' }}>
              <label htmlFor={catId}>Target Category</label>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                style={{ minBlockSize: '26px', padding: '0.15rem 0.5rem', fontSize: '0.75rem' }}
                onClick={onRefreshCategories}
              >
                <RefreshCw size={12} aria-hidden="true" /> Refresh categories
              </button>
            </div>
            <select id={catId} value={targetCatId} onChange={(e) => setTargetCatId(e.target.value)}>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.doc_count} docs)
                </option>
              ))}
            </select>
          </div>
        </div>

        <div className="form-grid" style={{ alignItems: 'center', marginBottom: '1rem' }}>
          <div className="field" style={{ marginBottom: 0 }}>
            <label htmlFor={countId}>Benchmark QA Count</label>
            <select
              id={countId}
              value={benchmarkCount}
              onChange={(e) => setBenchmarkCount(Number(e.target.value))}
            >
              <option value={5}>5 Questions (Quick Smoke)</option>
              <option value={10}>10 Questions (Standard)</option>
              <option value={25}>25 Questions (Extended)</option>
              <option value={50}>50 Questions (Comprehensive)</option>
              <option value={100}>100 Questions (Full Stress)</option>
            </select>
          </div>

          <label className="checkbox-item" style={{ marginTop: '1.2rem' }}>
            <input
              type="checkbox"
              checked={autoApply}
              onChange={(e) => setAutoApply(e.target.checked)}
            />
            Auto-learn &amp; index verified corrections for failed/conflicted QAs
          </label>
        </div>

        {/* Two side-by-side Primary Document & Pre-made QA Dataset cards (Screenshot 2) */}
        <div className="split-grid-2" style={{ marginBottom: '1.15rem' }}>
          <div className="qa-dropzone">
            <div style={{ flex: 1, minWidth: '210px' }}>
              <div style={{ fontWeight: 700, marginBottom: '0.25rem' }}>
                Click to select primary document
              </div>
              <div className="field-hint" style={{ marginBottom: '0.5rem' }}>
                PDF, DOCX, MD, or TXT (Max 100MB)
              </div>
              <label htmlFor={primSelId} className="visually-hidden">
                Select uploaded primary document
              </label>
              <select
                id={primSelId}
                value={primaryDocId}
                onChange={(e) => setPrimaryDocId(e.target.value)}
              >
                <option value="">-- Select uploaded file in category --</option>
                {catFiles.map((f) => (
                  <option key={f.id} value={f.id}>
                    {f.original_filename} ({f.page_count}p)
                  </option>
                ))}
              </select>
            </div>
            <div>
              <input
                ref={primaryUploadRef}
                type="file"
                accept=".pdf,.docx,.md,.txt"
                hidden
                onChange={(e) => handleUploadPrimaryDoc(e.target.files?.[0])}
              />
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => primaryUploadRef.current?.click()}
              >
                <UploadCloud size={15} aria-hidden="true" />
                Browse File
              </button>
            </div>
          </div>

          <div className="qa-dropzone">
            <div style={{ flex: 1, minWidth: '210px' }}>
              <div style={{ fontWeight: 700, marginBottom: '0.25rem' }}>
                Optional: Pre-made QA Dataset
              </div>
              <div className="field-hint" style={{ marginBottom: '0.5rem' }}>
                {qaDatasetName || 'Upload QA pairs (.json/.txt) or enter custom ground-truth Q&As'}
              </div>
              <div className="btn-row">
                <button
                  type="button"
                  className="btn btn-outline-accent btn-sm"
                  onClick={() => setPasteModalOpen(true)}
                >
                  <Plus size={13} aria-hidden="true" />
                  Add / Paste Q&amp;As
                </button>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  onClick={() => setHowModalOpen(true)}
                >
                  <BookOpen size={13} aria-hidden="true" />
                  How to Make?
                </button>
                {qaPairs.length > 0 ? (
                  <button
                    type="button"
                    className="btn btn-outline-danger btn-sm"
                    onClick={() => {
                      setQaPairs([]);
                      setQaDatasetName('');
                    }}
                  >
                    Clear ({qaPairs.length})
                  </button>
                ) : null}
              </div>
            </div>
            <div>
              <input
                ref={qaFileInputRef}
                type="file"
                accept=".json,.txt"
                hidden
                onChange={(e) => handleQaDatasetFile(e.target.files?.[0])}
              />
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => qaFileInputRef.current?.click()}
              >
                <FileText size={15} aria-hidden="true" />
                Choose File
              </button>
            </div>
          </div>
        </div>

        <div style={{ display: 'flex', justifyContent: 'flex-end' }}>
          <button
            type="button"
            className="btn btn-primary"
            disabled={running || !targetCatId}
            onClick={handleRunPipeline}
          >
            <Play size={16} aria-hidden="true" />
            {running ? 'Running QA Verification & Auto-Correction...' : 'Run Full QA & Auto-Correction Pipeline'}
          </button>
        </div>
      </section>

      {/* Latest Run Results Table */}
      {latestRun ? (
        <section className="card" aria-labelledby="latest-qa-run-heading">
          <div className="card-header">
            <h2 id="latest-qa-run-heading" className="card-title">
              Latest QA Verification Results ({latestRun.provider}/{latestRun.model})
            </h2>
            <div className="btn-row">
              <span className="badge badge-amber">Before: {latestRun.accuracy_before}%</span>
              <span className="badge badge-green">After Learning: {latestRun.accuracy_after}%</span>
              <span className="badge badge-blue">
                Passed {latestRun.passed_count}/{latestRun.total_count} • Corrected {latestRun.corrected_count}
              </span>
            </div>
          </div>

          <div className="table-wrapper" tabIndex={0} role="region" aria-label="QA verification run results">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Expected Ground Truth</th>
                  <th scope="col">RAG Output</th>
                  <th scope="col">Verdict</th>
                </tr>
              </thead>
              <tbody>
                {(latestRun.results || []).map((r, idx) => (
                  <tr key={idx}>
                    <td>{r.question}</td>
                    <td>{r.expected_answer}</td>
                    <td>
                      <div>{r.rag_answer}</div>
                      {r.rag_answer_after ? (
                        <div style={{ marginTop: '0.35rem', color: 'var(--green)', fontSize: '0.8rem' }}>
                          <strong>After Learning ({r.status_after}):</strong> {r.rag_answer_after}
                        </div>
                      ) : null}
                    </td>
                    <td>
                      <span
                        className={`badge ${
                          r.status === 'PASS'
                            ? 'badge-green'
                            : r.status === 'MISSING'
                            ? 'badge-amber'
                            : 'badge-red'
                        }`}
                      >
                        {r.status}
                      </span>
                      {r.auto_corrected ? (
                        <div className="field-hint" style={{ marginTop: '0.25rem' }}>
                          Auto-learned into index
                        </div>
                      ) : null}
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Human-in-the-Loop QA Modifier & Corrector Ledger */}
      <section className="card" aria-labelledby="qa-modifier-heading">
        <div className="card-header">
          <div>
            <h2 id="qa-modifier-heading" className="card-title">
              QA Modifier &amp; Corrector — Train RAG on Human-Authorized Answers
            </h2>
            <p className="brand-subtitle">
              If RAG gives an incomplete or wrong answer, enter or edit the ground-truth Q&amp;A for the primary document. Saving indexes it immediately as Supervised (Human Authorized).
            </p>
          </div>
        </div>

        <form onSubmit={handleSaveManualCorrection} style={{ marginBottom: '1.25rem' }}>
          <div className="form-grid">
            <div className="field">
              <label htmlFor="mod-q">Question</label>
              <input
                id="mod-q"
                type="text"
                required
                placeholder="e.g., What is the exact foreclosure fee at 18 months?"
                value={modQuestion}
                onChange={(e) => setModQuestion(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor="mod-sec">Policy Section / Clause Reference</label>
              <input
                id="mod-sec"
                type="text"
                placeholder="e.g., Section 6.2 — Foreclosure Rules"
                value={modSection}
                onChange={(e) => setModSection(e.target.value)}
              />
            </div>
          </div>

          <div className="field">
            <label htmlFor="mod-a">Authoritative Ground-Truth Answer</label>
            <textarea
              id="mod-a"
              required
              placeholder="Enter the exact verified answer with figures and conditions..."
              value={modAnswer}
              onChange={(e) => setModAnswer(e.target.value)}
            />
          </div>

          <div className="field">
            <label htmlFor="mod-n">Reviewer Notes (Optional)</label>
            <input
              id="mod-n"
              type="text"
              placeholder="Reason for correction or conflict resolution note"
              value={modNotes}
              onChange={(e) => setModNotes(e.target.value)}
            />
          </div>

          <div className="btn-row">
            <button type="submit" className="btn btn-green">
              <CheckCircle2 size={16} aria-hidden="true" />
              {editingId ? 'Update Correction & Re-Index' : 'Save Q&A Correction & Teach RAG'}
            </button>
            {editingId ? (
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => {
                  setEditingId('');
                  setModQuestion('');
                  setModAnswer('');
                  setModSection('');
                  setModNotes('');
                }}
              >
                Cancel Edit
              </button>
            ) : null}
          </div>
        </form>

        <div className="table-wrapper" tabIndex={0} role="region" aria-label="Stored QA corrections">
          <table className="data-table">
            <caption>Stored Ground-Truth QA Corrections for Selected Category ({corrections.length})</caption>
            <thead>
              <tr>
                <th scope="col">Question</th>
                <th scope="col">Verified Answer</th>
                <th scope="col">Section / Status</th>
                <th scope="col">Actions</th>
              </tr>
            </thead>
            <tbody>
              {corrections.length === 0 ? (
                <tr>
                  <td colSpan={4} style={{ textAlign: 'center', color: 'var(--text-soft)' }}>
                    No QA corrections stored for this category yet.
                  </td>
                </tr>
              ) : (
                corrections.map((c) => (
                  <tr key={c.id}>
                    <td>{c.question}</td>
                    <td>{c.expected_answer}</td>
                    <td>
                      <div>{c.section_ref}</div>
                      <span className={`badge ${c.applied_to_index ? 'badge-green' : 'badge-amber'}`}>
                        {c.applied_to_index ? 'Indexed (Learned)' : c.status}
                      </span>
                    </td>
                    <td>
                      <div className="btn-row">
                        <button
                          type="button"
                          className="btn btn-outline btn-sm"
                          onClick={() => {
                            setEditingId(c.id);
                            setModQuestion(c.question);
                            setModAnswer(c.expected_answer);
                            setModSection(c.section_ref || '');
                            setModNotes(c.notes || '');
                          }}
                        >
                          Modify
                        </button>
                        {!c.applied_to_index ? (
                          <button
                            type="button"
                            className="btn btn-green btn-sm"
                            onClick={() => handleApplyExisting(c.id)}
                          >
                            Learn
                          </button>
                        ) : null}
                        <button
                          type="button"
                          className="btn btn-outline-danger btn-sm"
                          onClick={() => handleDeleteCorrection(c.id)}
                        >
                          <Trash2 size={13} aria-hidden="true" />
                        </button>
                      </div>
                    </td>
                  </tr>
                ))
              )}
            </tbody>
          </table>
        </div>
      </section>

      {/* Paste / Add Q&As Modal */}
      <ModalDialog
        open={pasteModalOpen}
        onClose={() => setPasteModalOpen(false)}
        title="Add / Paste Pre-made Q&A Pairs"
        footer={
          <>
            <button type="button" className="btn btn-outline" onClick={() => setPasteModalOpen(false)}>
              Cancel
            </button>
            <button type="button" className="btn btn-primary" onClick={handleParsePastedQas}>
              Load Q&amp;A Dataset
            </button>
          </>
        }
      >
        <div className="field">
          <label htmlFor="paste-qa-area">
            Paste JSON array or Q:/A: plain text pairs
          </label>
          <textarea
            id="paste-qa-area"
            style={{ minHeight: '220px', fontFamily: 'monospace', fontSize: '0.84rem' }}
            placeholder={`Q: What is the foreclosure charge within 18 months?\nA: 3% of the outstanding principal plus 18% GST under Section 6.2.\n\nQ: What is the minimum FD deposit?\nA: ₹1,000 per booking.`}
            value={pasteText}
            onChange={(e) => setPasteText(e.target.value)}
          />
        </div>
      </ModalDialog>

      {/* How to Make Guide Modal */}
      <ModalDialog
        open={howModalOpen}
        onClose={() => setHowModalOpen(false)}
        title="How to Prepare a Pre-made QA Dataset (.json or .txt)"
        footer={
          <button type="button" className="btn btn-primary" onClick={() => setHowModalOpen(false)}>
            Got it
          </button>
        }
      >
        <p>You can supply ground-truth question &amp; answer pairs in either JSON or plain text format:</p>
        <strong>Option 1: JSON Format (.json)</strong>
        <pre style={{ background: 'var(--surface-muted)', padding: '0.75rem', borderRadius: '8px', overflowX: 'auto', fontSize: '0.82rem' }}>
{`[
  {
    "question": "What is the senior citizen FD rate for 1 year?",
    "expected_answer": "8.00% p.a. (0.50% over the regular 7.50% rate).",
    "section": "Section 1"
  }
]`}
        </pre>
        <strong>Option 2: Plain Text Format (.txt)</strong>
        <pre style={{ background: 'var(--surface-muted)', padding: '0.75rem', borderRadius: '8px', overflowX: 'auto', fontSize: '0.82rem' }}>
{`Q: What is the UPI limit for 24 hours after resetting my PIN?
A: Outward UPI payments are capped at ₹5,000 for 24 hours.

Q: What is the minimum Mutual Fund SIP?
A: ₹100 per month with 0% distributor commission.`}
        </pre>
      </ModalDialog>
    </div>
  );
}

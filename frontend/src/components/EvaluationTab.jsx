import { useEffect, useState } from 'react';
import { Activity, BarChart3, Play, Settings2 } from 'lucide-react';
import { api } from '../services/api';

export default function EvaluationTab({ akmStatus, isAdmin = false }) {
  const [evalRes, setEvalRes] = useState(null);
  const [ablation, setAblation] = useState([]);
  const [e2eRes, setE2eRes] = useState(null);
  const [obs, setObs] = useState(null);
  const [settings, setSettings] = useState(null);
  const [loadingRet, setLoadingRet] = useState(false);
  const [loadingE2E, setLoadingE2E] = useState(false);
  const [msg, setMsg] = useState({ type: '', text: '' });

  const loadMeta = async () => {
    try {
      const [obsData, setData] = await Promise.all([api.getObservability(), api.getSettings()]);
      setObs(obsData);
      setSettings(setData);
    } catch {
      // ignore
    }
  };

  useEffect(() => {
    loadMeta();
  }, []);

  const handleRunRetrieval = async () => {
    setLoadingRet(true);
    setMsg({ type: '', text: '' });
    try {
      const res = await api.runRetrievalEval({ include_ablation: true });
      setEvalRes(res.evaluation);
      setAblation(res.ablation || []);
      setMsg({ type: 'success', text: 'Completed 26-question Retrieval & Configuration Ablation benchmark.' });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setLoadingRet(false);
    }
  };

  const handleRunE2E = async () => {
    setLoadingE2E(true);
    setMsg({ type: '', text: '' });
    try {
      const res = await api.runE2EEval();
      setE2eRes(res);
      await loadMeta();
      setMsg({ type: 'success', text: 'Completed End-to-End LLM Groundedness & Citation benchmark.' });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setLoadingE2E(false);
    }
  };

  const handleSaveSettings = async (e) => {
    e.preventDefault();
    if (!settings) return;
    try {
      const updated = await api.updateSettings({
        chunk_size: Number(settings.chunk_size),
        chunk_overlap: Number(settings.chunk_overlap),
        retrieval_top_k: Number(settings.retrieval_top_k),
        dense_weight: Number(settings.dense_weight),
        bm25_weight: Number(settings.bm25_weight),
        relevance_threshold: Number(settings.relevance_threshold),
      });
      setSettings(updated);
      setMsg({ type: 'success', text: 'Updated runtime RAG parameters (rebuild category index for chunking changes).' });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div>
      {msg.text ? (
        <div className={`alert ${msg.type === 'error' ? 'alert-error' : 'alert-success'}`} role="status">
          <span>{msg.text}</span>
        </div>
      ) : null}

      {/* Controls & Benchmarks */}
      <section className="card" aria-labelledby="eval-heading">
        <div className="card-header">
          <div>
            <h2 id="eval-heading" className="card-title">
              <BarChart3 size={19} aria-hidden="true" />
              RAG Evaluation, Ablation &amp; Hallucination Metrics
            </h2>
            <p className="brand-subtitle">
              Evaluates Precision@K, Recall@K, MRR, Keyword Coverage, Citation Accuracy, and Out-of-Scope Abstention across 26 benchmark queries.
            </p>
          </div>
          <div className="btn-row">
            <button type="button" className="btn btn-primary" disabled={loadingRet} onClick={handleRunRetrieval}>
              <Play size={15} aria-hidden="true" />
              {loadingRet ? 'Running Retrieval Eval...' : 'Run Retrieval & Ablation Eval'}
            </button>
            <button
              type="button"
              className="btn btn-green"
              disabled={loadingE2E || !akmStatus?.akm_connected}
              onClick={handleRunE2E}
              title={!akmStatus?.akm_connected ? 'Add Gemini or Groq key in API Keys first' : undefined}
            >
              <Play size={15} aria-hidden="true" />
              {loadingE2E ? 'Running Full LLM Eval...' : 'Run Full End-to-End LLM Eval'}
            </button>
          </div>
        </div>

        {evalRes ? (
          <>
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-label">Recall@K</div>
                <div className="stat-value">{(evalRes.summary.recall_at_k * 100).toFixed(1)}%</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Precision@K</div>
                <div className="stat-value">{(evalRes.summary.precision_at_k * 100).toFixed(1)}%</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">MRR</div>
                <div className="stat-value">{evalRes.summary.mrr}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Keyword Coverage</div>
                <div className="stat-value">{(evalRes.summary.keyword_coverage * 100).toFixed(1)}%</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Abstention Accuracy</div>
                <div className="stat-value">{(evalRes.summary.abstention_accuracy * 100).toFixed(1)}%</div>
              </div>
            </div>

            {ablation.length > 0 ? (
              <div className="table-wrapper" tabIndex={0} role="region" aria-label="Configuration ablation comparison" style={{ marginBottom: '1.25rem' }}>
                <table className="data-table">
                  <caption>Configuration Ablation Comparison (Dense vs Hybrid vs Deduplication)</caption>
                  <thead>
                    <tr>
                      <th scope="col">Configuration</th>
                      <th scope="col">Precision@K</th>
                      <th scope="col">Recall@K</th>
                      <th scope="col">MRR</th>
                      <th scope="col">Keyword Coverage</th>
                      <th scope="col">Abstention</th>
                    </tr>
                  </thead>
                  <tbody>
                    {ablation.map((row) => (
                      <tr key={row.configuration}>
                        <th scope="row">{row.configuration}</th>
                        <td>{(row.precision_at_k * 100).toFixed(1)}%</td>
                        <td>{(row.recall_at_k * 100).toFixed(1)}%</td>
                        <td>{row.mrr}</td>
                        <td>{(row.keyword_coverage * 100).toFixed(1)}%</td>
                        <td>{(row.abstention_accuracy * 100).toFixed(1)}%</td>
                      </tr>
                    ))}
                  </tbody>
                </table>
              </div>
            ) : null}

            <div className="table-wrapper" tabIndex={0} role="region" aria-label="Per-question retrieval benchmark results">
              <table className="data-table">
                <caption>Per-Question Retrieval Breakdown (26 Benchmark Queries)</caption>
                <thead>
                  <tr>
                    <th scope="col">ID &amp; Type</th>
                    <th scope="col">Question</th>
                    <th scope="col">Expected PDF</th>
                    <th scope="col">Top Retrieved</th>
                    <th scope="col">Dense Sim</th>
                    <th scope="col">Status</th>
                  </tr>
                </thead>
                <tbody>
                  {evalRes.results.map((r) => (
                    <tr key={r.id}>
                      <td>
                        <strong>{r.id}</strong>
                        <div className="field-hint">{r.question_type}</div>
                      </td>
                      <td>{r.question}</td>
                      <td>{r.expected_source || 'Abstain'}</td>
                      <td>{(r.top_retrieved_sources || []).join(', ')}</td>
                      <td>{r.max_dense_score}</td>
                      <td>
                        <span className={`badge ${r.status === 'PASS' ? 'badge-green' : 'badge-red'}`}>
                          {r.status}
                        </span>
                      </td>
                    </tr>
                  ))}
                </tbody>
              </table>
            </div>
          </>
        ) : (
          <p className="field-hint">
            Click <strong>Run Retrieval &amp; Ablation Eval</strong> to evaluate live ChromaDB + BM25 retrieval across all 26 FinBase queries (no LLM key required).
          </p>
        )}
      </section>

      {e2eRes ? (
        <section className="card" aria-labelledby="e2e-heading">
          <div className="card-header">
            <h2 id="e2e-heading" className="card-title">End-to-End LLM Answer &amp; Citation Results</h2>
            <div className="btn-row">
              <span className="badge badge-green">Correctness: {(e2eRes.summary.answer_correctness * 100).toFixed(1)}%</span>
              <span className="badge badge-blue">Citation Acc: {(e2eRes.summary.citation_accuracy * 100).toFixed(1)}%</span>
              <span className="badge badge-purple">Abstention: {(e2eRes.summary.abstention_accuracy * 100).toFixed(1)}%</span>
            </div>
          </div>
          <div className="table-wrapper" tabIndex={0} role="region" aria-label="End-to-end LLM evaluation results">
            <table className="data-table">
              <thead>
                <tr>
                  <th scope="col">Question</th>
                  <th scope="col">Expected</th>
                  <th scope="col">Generated Answer</th>
                  <th scope="col">Citations</th>
                  <th scope="col">Status</th>
                </tr>
              </thead>
              <tbody>
                {e2eRes.results.map((r) => (
                  <tr key={r.id}>
                    <td>{r.question}</td>
                    <td>{r.expected_answer}</td>
                    <td>{r.actual_answer}</td>
                    <td>{(r.sources || []).join(', ') || 'None'}</td>
                    <td>
                      <span className={`badge ${r.status === 'PASS' ? 'badge-green' : 'badge-red'}`}>
                        {r.status}
                      </span>
                    </td>
                  </tr>
                ))}
              </tbody>
            </table>
          </div>
        </section>
      ) : null}

      {/* Runtime Tuning & Observability */}
      <div className="split-grid-2">
        <section className="card" aria-labelledby="tuning-heading">
          <div className="card-header">
            <h2 id="tuning-heading" className="card-title">
              <Settings2 size={18} aria-hidden="true" />
              Runtime RAG Hyperparameters (Dynamic)
            </h2>
          </div>
          {settings ? (
            <form onSubmit={handleSaveSettings}>
              <div className="form-grid">
                <div className="field">
                  <label htmlFor="cfg-cs">Chunk Size (chars)</label>
                  <input
                    id="cfg-cs"
                    type="number"
                    value={settings.chunk_size}
                    onChange={(e) => setSettings({ ...settings, chunk_size: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label htmlFor="cfg-co">Chunk Overlap</label>
                  <input
                    id="cfg-co"
                    type="number"
                    value={settings.chunk_overlap}
                    onChange={(e) => setSettings({ ...settings, chunk_overlap: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label htmlFor="cfg-tk">Retrieval Top-K</label>
                  <input
                    id="cfg-tk"
                    type="number"
                    value={settings.retrieval_top_k}
                    onChange={(e) => setSettings({ ...settings, retrieval_top_k: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label htmlFor="cfg-rt">Relevance Threshold (0–0.95)</label>
                  <input
                    id="cfg-rt"
                    type="number"
                    step="0.01"
                    value={settings.relevance_threshold}
                    onChange={(e) => setSettings({ ...settings, relevance_threshold: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label htmlFor="cfg-dw">Dense Vector Weight</label>
                  <input
                    id="cfg-dw"
                    type="number"
                    step="0.05"
                    value={settings.dense_weight}
                    onChange={(e) => setSettings({ ...settings, dense_weight: e.target.value })}
                  />
                </div>
                <div className="field">
                  <label htmlFor="cfg-bw">BM25 Lexical Weight</label>
                  <input
                    id="cfg-bw"
                    type="number"
                    step="0.05"
                    value={settings.bm25_weight}
                    onChange={(e) => setSettings({ ...settings, bm25_weight: e.target.value })}
                  />
                </div>
              </div>
              <button type="submit" className="btn btn-outline-accent" disabled={!isAdmin}>
                {isAdmin ? 'Save Runtime Parameters' : 'Admin Sign-In Required to Save'}
              </button>
            </form>
          ) : null}
        </section>

        <section className="card" aria-labelledby="obs-heading">
          <div className="card-header">
            <h2 id="obs-heading" className="card-title">
              <Activity size={18} aria-hidden="true" />
              Live Query Observability
            </h2>
            <button type="button" className="btn btn-outline btn-sm" onClick={loadMeta}>
              Refresh
            </button>
          </div>
          {obs ? (
            <div className="stats-grid">
              <div className="stat-card">
                <div className="stat-label">Total Queries</div>
                <div className="stat-value">{obs.total_queries}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Grounded</div>
                <div className="stat-value">{obs.grounded_count}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Abstained</div>
                <div className="stat-value">{obs.abstained_count}</div>
              </div>
              <div className="stat-card">
                <div className="stat-label">Avg Latency</div>
                <div className="stat-value">{obs.avg_total_ms} ms</div>
              </div>
            </div>
          ) : null}
        </section>
      </div>
    </div>
  );
}

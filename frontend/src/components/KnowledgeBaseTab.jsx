import { useId, useRef, useState } from 'react';
import {
  CheckCircle2,
  ChevronDown,
  ChevronUp,
  Database,
  Download,
  Edit3,
  Eye,
  FileCheck,
  FileText,
  Folder,
  Lock,
  Plus,
  RefreshCw,
  Shield,
  ShieldAlert,
  Sparkles,
  Trash2,
  Unlock,
  UploadCloud,
} from 'lucide-react';
import { api } from '../services/api';
import ModalDialog from './ModalDialog';

const CONTENT_MARKING_OPTIONS = [
  { value: 'General', label: 'General (Manual / Primary)' },
  { value: 'Intelligent (AI Generated)', label: 'Intelligent (AI Generated)' },
  { value: 'Supervised (Human Authorized)', label: 'Supervised (Human Authorized)' },
];

export default function KnowledgeBaseTab({
  categories,
  personas,
  complianceProfiles,
  onRefresh,
  onOpenQaWithCategory,
}) {
  // Upload Form State (Screenshot 1)
  const [selectedCat, setSelectedCat] = useState('__new__');
  const [newCatName, setNewCatName] = useState('');
  const [newCatVis, setNewCatVis] = useState('public');
  const [markings, setMarkings] = useState(['General']);
  const [selectedFiles, setSelectedFiles] = useState([]);
  const [uploading, setUploading] = useState(false);

  // Category filter & busy state
  const [visFilter, setVisFilter] = useState('all');
  const [busyCatId, setBusyCatId] = useState('');
  const [statusMsg, setStatusMsg] = useState({ type: '', text: '' });

  // Redaction rulebook expanded state
  const [openRedaction, setOpenRedaction] = useState({});
  const [newRuleInputs, setNewRuleInputs] = useState({});

  // Modals
  const [filesModal, setFilesModal] = useState({ open: false, category: null, files: [], error: '' });
  const [chunksModal, setChunksModal] = useState({ open: false, category: null, docId: '', query: '', chunks: [], total: 0, loading: false });
  const [fileActionPane, setFileActionPane] = useState({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
  const [verifierModal, setVerifierModal] = useState({ open: false, report: null });
  const [confirmModal, setConfirmModal] = useState({ open: false, type: '', category: null });

  const fileInputRef = useRef(null);
  const catSelectId = useId();
  const newCatInputId = useId();
  const fileUploadId = useId();

  const toggleMarking = (val) => {
    setMarkings((prev) =>
      prev.includes(val) ? prev.filter((item) => item !== val) : [...prev, val]
    );
  };

  const handleUpload = async (e) => {
    e.preventDefault();
    setStatusMsg({ type: '', text: '' });

    if (markings.length === 0) {
      setStatusMsg({ type: 'error', text: 'Select at least one Content Marking / Type.' });
      return;
    }
    if (selectedFiles.length === 0) {
      setStatusMsg({ type: 'error', text: 'Please choose at least one file (.pdf, .md, .txt, .docx, .csv, .json).' });
      return;
    }
    if (selectedCat === '__new__' && !newCatName.trim()) {
      setStatusMsg({ type: 'error', text: 'Enter a name for the new RAG category or select an existing category.' });
      return;
    }

    const fd = new FormData();
    if (selectedCat === '__new__') {
      fd.append('new_category_name', newCatName.trim());
      fd.append('new_category_visibility', newCatVis);
    } else {
      fd.append('category_id', selectedCat);
    }
    fd.append('content_markings', JSON.stringify(markings));
    for (const f of selectedFiles) {
      fd.append('files', f);
    }

    setUploading(true);
    try {
      const res = await api.uploadDocuments(fd);
      const act = res.index_action?.action || 'indexed';
      setStatusMsg({
        type: 'success',
        text: `Uploaded ${res.uploaded_documents.length} file(s) to "${res.category.name}" (${act}: ${res.category.chunk_count} total chunks).`,
      });
      setNewCatName('');
      setSelectedFiles([]);
      if (fileInputRef.current) fileInputRef.current.value = '';
      if (res.category?.id) setSelectedCat(res.category.id);
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    } finally {
      setUploading(false);
    }
  };

  const openFilesModal = async (cat) => {
    try {
      const res = await api.listCategoryFiles(cat.id);
      setFilesModal({ open: true, category: res.category, files: res.files, error: '' });
      setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const openChunksModal = async (cat, docId = '', q = '') => {
    setChunksModal((p) => ({ ...p, open: true, category: cat, docId, query: q, loading: true }));
    try {
      const res = await api.listCategoryChunks(cat.id, docId, q);
      setChunksModal({
        open: true,
        category: res.category || cat,
        docId,
        query: q,
        chunks: res.chunks || [],
        total: res.total_chunks || 0,
        loading: false,
      });
    } catch (err) {
      setChunksModal((p) => ({ ...p, loading: false }));
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const handleOpenRawEditor = async (doc) => {
    setFilesModal((prev) => ({ ...prev, error: '' }));
    try {
      const res = await api.getFileRawText(doc.category_id, doc.id);
      setFileActionPane({
        mode: 'edit_raw',
        doc,
        text: res.text || '',
        exceptionsText: '',
        customPhrase: '',
        saving: false,
      });
    } catch (err) {
      setFilesModal((prev) => ({ ...prev, error: `Failed to load raw text: ${err.message}` }));
    }
  };

  const handleOpenRedactPane = (doc) => {
    setFileActionPane({
      mode: 'redact',
      doc,
      text: '',
      exceptionsText: '',
      customPhrase: '',
      saving: false,
    });
  };

  const handleOpenExceptionsPane = (doc) => {
    const list = doc.doc_metadata?.ai_exceptions || [];
    setFileActionPane({
      mode: 'exceptions',
      doc,
      text: '',
      exceptionsText: list.join('\n'),
      customPhrase: '',
      saving: false,
    });
  };

  const handleSaveRawText = async () => {
    const { doc, text } = fileActionPane;
    if (!doc || !text.trim()) return;
    setFileActionPane((p) => ({ ...p, saving: true }));
    try {
      const res = await api.saveFileRawText(doc.category_id, doc.id, text);
      setFilesModal((prev) => ({
        ...prev,
        category: res.category,
        files: prev.files.map((f) => (f.id === doc.id ? res.document : f)),
      }));
      setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
      setStatusMsg({ type: 'success', text: `Saved edited raw text for "${doc.original_filename}" and updated index.` });
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
      setFileActionPane((p) => ({ ...p, saving: false }));
    }
  };

  const handleApplyRedact = async () => {
    const { doc, customPhrase } = fileActionPane;
    if (!doc) return;
    setFileActionPane((p) => ({ ...p, saving: true }));
    try {
      const res = await api.redactFileText(doc.category_id, doc.id, customPhrase);
      setFilesModal((prev) => ({
        ...prev,
        category: res.category,
        files: prev.files.map((f) => (f.id === doc.id ? res.document : f)),
      }));
      setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
      const appliedStr = res.redactions_applied?.length ? res.redactions_applied.join(', ') : 'No sensitive patterns matched';
      setStatusMsg({ type: 'success', text: `Redaction complete on "${doc.original_filename}" (${appliedStr}).` });
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
      setFileActionPane((p) => ({ ...p, saving: false }));
    }
  };

  const handleSaveExceptions = async () => {
    const { doc, exceptionsText } = fileActionPane;
    if (!doc) return;
    setFileActionPane((p) => ({ ...p, saving: true }));
    const exceptions = exceptionsText.split('\n').map((s) => s.trim()).filter(Boolean);
    try {
      const res = await api.saveFileExceptions(doc.category_id, doc.id, exceptions);
      setFilesModal((prev) => ({
        ...prev,
        category: res.category,
        files: prev.files.map((f) => (f.id === doc.id ? res.document : f)),
      }));
      setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
      setStatusMsg({ type: 'success', text: `Saved ${exceptions.length} AI exception rule(s) for "${doc.original_filename}".` });
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
      setFileActionPane((p) => ({ ...p, saving: false }));
    }
  };

  const handleToggleFileMarking = async (doc, markVal) => {
    const curr = doc.content_markings || [];
    const next = curr.includes(markVal) ? curr.filter((m) => m !== markVal) : [...curr, markVal];
    if (next.length === 0) return;
    try {
      const res = await api.updateFileMarkings(doc.category_id, doc.id, next);
      setFilesModal((prev) => ({
        ...prev,
        category: res.category,
        files: prev.files.map((f) => (f.id === doc.id ? res.document : f)),
      }));
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const handleDeleteFile = async (doc) => {
    try {
      await api.deleteCategoryFile(doc.category_id, doc.id);
      const res = await api.listCategoryFiles(doc.category_id);
      setFilesModal((prev) => ({ ...prev, category: res.category, files: res.files }));
      if (fileActionPane.doc?.id === doc.id) {
        setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false });
      }
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const handleIndexAction = async (cat, action) => {
    setBusyCatId(cat.id);
    setStatusMsg({ type: '', text: '' });
    try {
      let res;
      if (action === 'build') res = await api.buildIndex(cat.id);
      else if (action === 'update') res = await api.updateIndex(cat.id);
      else if (action === 'delete_index') res = await api.deleteIndex(cat.id);
      else if (action === 'delete_cat') res = await api.deleteCategory(cat.id);
      setStatusMsg({
        type: 'success',
        text:
          action === 'delete_cat'
            ? `Deleted category "${cat.name}" and purged its vector & BM25 index.`
            : `Action "${action}" completed for "${cat.name}".`,
      });
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    } finally {
      setBusyCatId('');
      setConfirmModal({ open: false, type: '', category: null });
    }
  };

  const handleFourStepVerifier = async (cat) => {
    setBusyCatId(cat.id);
    try {
      const report = await api.verifyCategory(cat.id);
      setVerifierModal({ open: true, report });
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    } finally {
      setBusyCatId('');
    }
  };

  const handlePatchCategory = async (catId, updates) => {
    try {
      await api.updateCategory(catId, updates);
      await onRefresh();
    } catch (err) {
      setStatusMsg({ type: 'error', text: err.message });
    }
  };

  const handleToggleRedactionRule = async (cat, ruleId) => {
    const nextRules = (cat.redaction_rules || []).map((r) =>
      r.id === ruleId ? { ...r, enabled: !r.enabled } : r
    );
    await handlePatchCategory(cat.id, { redaction_rules: nextRules });
  };

  const handleAddRedactionRule = async (cat) => {
    const draft = newRuleInputs[cat.id] || {};
    if (!draft.name?.trim() || !draft.pattern?.trim()) return;
    const nextRules = [
      ...(cat.redaction_rules || []),
      {
        id: `custom_${Date.now()}`,
        name: draft.name.trim(),
        pattern: draft.pattern.trim(),
        replacement: draft.replacement?.trim() || '[REDACTED]',
        enabled: true,
      },
    ];
    await handlePatchCategory(cat.id, { redaction_rules: nextRules });
    setNewRuleInputs((prev) => ({ ...prev, [cat.id]: { name: '', pattern: '', replacement: '' } }));
  };

  const filteredCategories = categories.filter((c) => {
    if (visFilter === 'public') return c.visibility === 'public';
    if (visFilter === 'private') return c.visibility === 'private';
    return true;
  });

  return (
    <div>
      {statusMsg.text ? (
        <div
          className={`alert ${statusMsg.type === 'error' ? 'alert-error' : 'alert-success'}`}
          role="status"
          aria-live="polite"
        >
          <span>{statusMsg.text}</span>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            onClick={() => setStatusMsg({ type: '', text: '' })}
          >
            Dismiss
          </button>
        </div>
      ) : null}

      {/* Upload New Documents Card (Screenshot 1) */}
      <section className="card" aria-labelledby="upload-docs-heading">
        <div className="card-header">
          <h2 id="upload-docs-heading" className="card-title">
            <UploadCloud size={19} aria-hidden="true" />
            Upload New Documents
          </h2>
        </div>

        <form onSubmit={handleUpload}>
          <div className="field">
            <label htmlFor={catSelectId}>1. Choose a Category</label>
            <select
              id={catSelectId}
              value={selectedCat}
              onChange={(e) => setSelectedCat(e.target.value)}
            >
              <option value="__new__">-- Create New RAG Category --</option>
              {categories.map((c) => (
                <option key={c.id} value={c.id}>
                  {c.name} ({c.visibility.toUpperCase()} • {c.doc_count} files)
                </option>
              ))}
            </select>
          </div>

          {selectedCat === '__new__' ? (
            <div className="form-grid" style={{ marginBottom: '0.75rem' }}>
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor={newCatInputId}>New Category Name</label>
                <input
                  id={newCatInputId}
                  type="text"
                  placeholder="e.g., Public RAG, Private Wealth Policy, Dental Care SOP"
                  value={newCatName}
                  onChange={(e) => setNewCatName(e.target.value)}
                />
              </div>
              <div className="field" style={{ marginBottom: 0 }}>
                <span className="field-label">Category Visibility</span>
                <div className="checkbox-row">
                  <label className="checkbox-item">
                    <input
                      type="radio"
                      name="newCatVis"
                      value="public"
                      checked={newCatVis === 'public'}
                      onChange={() => setNewCatVis('public')}
                    />
                    Public RAG
                  </label>
                  <label className="checkbox-item">
                    <input
                      type="radio"
                      name="newCatVis"
                      value="private"
                      checked={newCatVis === 'private'}
                      onChange={() => setNewCatVis('private')}
                    />
                    Private RAG
                  </label>
                </div>
              </div>
            </div>
          ) : null}

          <fieldset style={{ border: 0, padding: 0, margin: '0 0 1rem' }}>
            <legend className="field-label" style={{ marginBottom: '0.35rem' }}>
              2. Content Marking / Type (Select at least one)
            </legend>
            <div className="checkbox-row">
              {CONTENT_MARKING_OPTIONS.map((opt) => (
                <label key={opt.value} className="checkbox-item">
                  <input
                    type="checkbox"
                    checked={markings.includes(opt.value)}
                    onChange={() => toggleMarking(opt.value)}
                  />
                  <span>{opt.label}</span>
                </label>
              ))}
            </div>
          </fieldset>

          <div className="field">
            <label htmlFor={fileUploadId}>3. Choose Files to Upload (.pdf, .md, .txt, .docx, .csv, .json)</label>
            <div className="file-drop-box">
              <input
                ref={fileInputRef}
                id={fileUploadId}
                type="file"
                multiple
                accept=".pdf,.md,.markdown,.txt,.docx,.csv,.json"
                onChange={(e) => setSelectedFiles(Array.from(e.target.files || []))}
              />
              <span className="field-hint">
                {selectedFiles.length
                  ? `${selectedFiles.length} file(s) selected: ${selectedFiles.map((f) => f.name).join(', ')}`
                  : 'First document builds the index automatically; new docs auto-update or queue for manual Update Index.'}
              </span>
            </div>
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={uploading}>
            <UploadCloud size={18} aria-hidden="true" />
            {uploading ? 'Uploading & Indexing...' : 'Upload Files'}
          </button>
        </form>
      </section>

      {/* Category Filter Toolbar */}
      <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', marginBottom: '1rem', flexWrap: 'wrap', gap: '0.75rem' }}>
        <h2 style={{ margin: 0, fontSize: '1.08rem' }}>
          RAG Knowledge Base Categories ({filteredCategories.length})
        </h2>
        <div className="btn-row">
          {['all', 'public', 'private'].map((v) => (
            <button
              key={v}
              type="button"
              className={`btn btn-sm ${visFilter === v ? 'btn-primary' : 'btn-outline'}`}
              onClick={() => setVisFilter(v)}
            >
              {v === 'all' ? 'All Categories' : `${v.toUpperCase()} RAG`}
            </button>
          ))}
        </div>
      </div>

      {/* Category Management Cards (Screenshot 3 Layout) */}
      {filteredCategories.map((cat) => {
        const isBusy = busyCatId === cat.id;
        const statusBadge =
          cat.index_status === 'active'
            ? { cls: 'badge-green', label: 'ACTIVE' }
            : cat.index_status === 'stale'
            ? { cls: 'badge-amber', label: 'UPDATE NEEDED' }
            : { cls: 'badge-red', label: cat.index_status === 'deleted' ? 'INDEX DELETED' : 'NO INDEX' };

        return (
          <article key={cat.id} className="category-card" aria-label={`Category ${cat.name}`}>
            <div className="category-card-top">
              <div style={{ display: 'flex', alignItems: 'center', gap: '0.65rem', flexWrap: 'wrap' }}>
                <Folder size={19} aria-hidden="true" />
                <strong style={{ fontSize: '1.02rem' }}>Category: {cat.name}</strong>
                <span className={`badge ${statusBadge.cls}`}>{statusBadge.label}</span>
                <span className={`badge ${cat.visibility === 'private' ? 'badge-amber' : 'badge-blue'}`}>
                  {cat.visibility === 'private' ? 'PRIVATE RAG' : 'PUBLIC RAG'}
                </span>
                <button
                  type="button"
                  className="btn btn-outline btn-sm"
                  style={{ minBlockSize: '26px', padding: '0.15rem 0.6rem', fontSize: '0.75rem' }}
                  onClick={() => openChunksModal(cat)}
                  title="Inspect all indexed chunks in this category"
                >
                  <Database size={12} aria-hidden="true" />
                  {cat.chunk_count} chunks (View)
                </button>
              </div>
              <button
                type="button"
                className="btn btn-outline-accent btn-sm"
                onClick={() => openFilesModal(cat)}
              >
                <Eye size={14} aria-hidden="true" />
                Files ({cat.doc_count})
              </button>
            </div>

            <div className="category-subbanner">
              <div>
                <strong>{cat.doc_count} file{cat.doc_count === 1 ? '' : 's'} attached</strong>
                <div className="field-hint">
                  Click button to view, edit content markings, preview text, or manage category files
                  {cat.pending_doc_count > 0 ? ` • ${cat.pending_doc_count} pending index update` : ''}
                </div>
              </div>
              <button type="button" className="btn btn-purple btn-sm" onClick={() => openFilesModal(cat)}>
                <Eye size={14} aria-hidden="true" />
                View Files ({cat.doc_count})
              </button>
            </div>

            <div className="category-actions-area">
              <div className="btn-row">
                <button type="button" className="btn btn-purple btn-sm" onClick={() => openFilesModal(cat)}>
                  <Eye size={14} aria-hidden="true" />
                  View Files ({cat.doc_count})
                </button>
                <button
                  type="button"
                  className="btn btn-green btn-sm"
                  disabled={isBusy || cat.doc_count === 0}
                  onClick={() => handleIndexAction(cat, 'update')}
                >
                  <Plus size={14} aria-hidden="true" />
                  Update Index
                </button>
                <button
                  type="button"
                  className="btn btn-amber btn-sm"
                  disabled={isBusy || cat.doc_count === 0}
                  onClick={() => handleIndexAction(cat, 'build')}
                >
                  <RefreshCw size={14} aria-hidden="true" />
                  Build Index
                </button>
                <button
                  type="button"
                  className="btn btn-red btn-sm"
                  disabled={isBusy || cat.chunk_count === 0}
                  onClick={() => setConfirmModal({ open: true, type: 'delete_index', category: cat })}
                >
                  <Trash2 size={14} aria-hidden="true" />
                  Delete Index
                </button>
                <button
                  type="button"
                  className="btn btn-outline-accent btn-sm"
                  disabled={isBusy}
                  onClick={() => handleFourStepVerifier(cat)}
                >
                  <Sparkles size={14} aria-hidden="true" />
                  4-Step Verifier ({cat.doc_count} Docs)
                </button>
                {onOpenQaWithCategory ? (
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => onOpenQaWithCategory(cat.id)}
                  >
                    <FileCheck size={14} aria-hidden="true" />
                    QA Corrector
                  </button>
                ) : null}
              </div>

              <div className="btn-row">
                <button
                  type="button"
                  className="btn btn-outline-danger btn-sm"
                  disabled={isBusy}
                  onClick={() => setConfirmModal({ open: true, type: 'delete_cat', category: cat })}
                >
                  <Trash2 size={14} aria-hidden="true" />
                  Delete Category
                </button>
                <button
                  type="button"
                  className="btn btn-blue btn-sm"
                  onClick={() => api.downloadBackup(cat.id, cat.slug).catch((e) => setStatusMsg({ type: 'error', text: e.message }))}
                >
                  <Download size={14} aria-hidden="true" />
                  Download Backup
                </button>
                <button
                  type="button"
                  className="btn btn-amber btn-sm"
                  onClick={() => {
                    const nextVis = cat.visibility === 'public' ? 'private' : 'public';
                    handlePatchCategory(cat.id, {
                      visibility: nextVis,
                      visible_business: nextVis === 'public',
                      visible_basic: nextVis === 'public',
                    });
                  }}
                >
                  {cat.visibility === 'public' ? (
                    <>
                      <Lock size={14} aria-hidden="true" />
                      Make Private
                    </>
                  ) : (
                    <>
                      <Unlock size={14} aria-hidden="true" />
                      Make Public
                    </>
                  )}
                </button>
              </div>
            </div>

            {/* Manage Access */}
            <div className="category-panel">
              <div className="panel-heading">
                <Shield size={16} aria-hidden="true" />
                Manage Access &amp; Indexing Mode
              </div>
              <div className="toggle-row">
                <span>Visible to Business Users</span>
                <label className="switch">
                  <input
                    type="checkbox"
                    aria-label={`Visible to Business Users for ${cat.name}`}
                    checked={cat.visible_business}
                    onChange={(e) => handlePatchCategory(cat.id, { visible_business: e.target.checked })}
                  />
                  <span className="switch-slider" />
                </label>
              </div>
              <div className="toggle-row">
                <span>Visible to Basic Users</span>
                <label className="switch">
                  <input
                    type="checkbox"
                    aria-label={`Visible to Basic Users for ${cat.name}`}
                    checked={cat.visible_basic}
                    onChange={(e) => handlePatchCategory(cat.id, { visible_basic: e.target.checked })}
                  />
                  <span className="switch-slider" />
                </label>
              </div>
              <div className="toggle-row">
                <span>Auto-Update Index on New Uploads (disable for Manual Update Index)</span>
                <label className="switch">
                  <input
                    type="checkbox"
                    aria-label={`Auto-Update Index on New Uploads for ${cat.name}`}
                    checked={cat.auto_update_index}
                    onChange={(e) => handlePatchCategory(cat.id, { auto_update_index: e.target.checked })}
                  />
                  <span className="switch-slider" />
                </label>
              </div>
            </div>

            {/* Show Redaction Rulebook */}
            <div className="category-panel">
              <button
                type="button"
                className="btn btn-outline btn-sm"
                aria-expanded={!!openRedaction[cat.id]}
                onClick={() =>
                  setOpenRedaction((prev) => ({ ...prev, [cat.id]: !prev[cat.id] }))
                }
              >
                <Database size={14} aria-hidden="true" />
                Show Redaction Rulebook ({(cat.redaction_rules || []).filter((r) => r.enabled).length} active)
                {openRedaction[cat.id] ? <ChevronUp size={14} /> : <ChevronDown size={14} />}
              </button>

              {openRedaction[cat.id] ? (
                <div style={{ marginTop: '0.85rem' }}>
                  {(cat.redaction_rules || []).map((r) => (
                    <div key={r.id} className="toggle-row" style={{ borderBottom: '1px solid var(--border)' }}>
                      <div>
                        <strong>{r.name}</strong>{' '}
                        <code style={{ fontSize: '0.78rem', color: 'var(--text-muted)' }}>{r.pattern}</code>{' '}
                        → <span className="badge badge-slate">{r.replacement}</span>
                      </div>
                      <label className="switch">
                        <input
                          type="checkbox"
                          aria-label={`Toggle redaction rule ${r.name}`}
                          checked={!!r.enabled}
                          onChange={() => handleToggleRedactionRule(cat, r.id)}
                        />
                        <span className="switch-slider" />
                      </label>
                    </div>
                  ))}
                  <div className="form-grid" style={{ marginTop: '0.75rem', alignItems: 'end' }}>
                    <div className="field" style={{ marginBottom: 0 }}>
                      <label>Rule Name</label>
                      <input
                        type="text"
                        placeholder="e.g., Account Number"
                        value={newRuleInputs[cat.id]?.name || ''}
                        onChange={(e) =>
                          setNewRuleInputs((p) => ({
                            ...p,
                            [cat.id]: { ...p[cat.id], name: e.target.value },
                          }))
                        }
                      />
                    </div>
                    <div className="field" style={{ marginBottom: 0 }}>
                      <label>Regex Pattern</label>
                      <input
                        type="text"
                        placeholder="e.g., \\bFB\\d{8}\\b"
                        value={newRuleInputs[cat.id]?.pattern || ''}
                        onChange={(e) =>
                          setNewRuleInputs((p) => ({
                            ...p,
                            [cat.id]: { ...p[cat.id], pattern: e.target.value },
                          }))
                        }
                      />
                    </div>
                    <button
                      type="button"
                      className="btn btn-outline-accent"
                      onClick={() => handleAddRedactionRule(cat)}
                    >
                      Add Redaction Rule
                    </button>
                  </div>
                </div>
              ) : null}
            </div>

            {/* Auto-Assign Persona */}
            <div className="category-panel">
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor={`persona_${cat.id}`}>
                  Auto-Assign Persona — Default persona for this knowledge base:
                </label>
                <select
                  id={`persona_${cat.id}`}
                  value={cat.default_persona_id || ''}
                  onChange={(e) =>
                    handlePatchCategory(cat.id, { default_persona_id: e.target.value || '' })
                  }
                >
                  <option value="">-- Manual Selection by User --</option>
                  {personas.map((p) => (
                    <option key={p.id} value={p.id}>
                      {p.name} ({p.role_title})
                    </option>
                  ))}
                </select>
              </div>
            </div>

            {/* Assign Compliance Profile */}
            <div className="category-panel">
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor={`comp_${cat.id}`}>
                  Assign Compliance Profile — Compliance rules for this knowledge base:
                </label>
                <select
                  id={`comp_${cat.id}`}
                  value={cat.compliance_profile_id || ''}
                  onChange={(e) =>
                    handlePatchCategory(cat.id, { compliance_profile_id: e.target.value || '' })
                  }
                >
                  <option value="">-- No compliance checks --</option>
                  {complianceProfiles.map((cp) => (
                    <option key={cp.id} value={cp.id}>
                      {cp.name} ({cp.strictness})
                    </option>
                  ))}
                </select>
              </div>
            </div>
          </article>
        );
      })}

      {/* View Files Modal (matching Screenshot Reference with Edit Raw Text, Redact Text, AI Exceptions, Delete, Download Backup) */}
      <ModalDialog
        open={filesModal.open}
        onClose={() => setFilesModal({ open: false, category: null, files: [], error: '' })}
        title={`${filesModal.category?.name || ''} • ${filesModal.files.length} file${filesModal.files.length === 1 ? '' : 's'} (${(filesModal.files.reduce((s, f) => s + (f.file_size || 0), 0) / 1024).toFixed(2)} KB)`}
        footer={
          <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', width: '100%', gap: '0.75rem', flexWrap: 'wrap' }}>
            <span className="field-hint">
              Showing {filesModal.files.length} of {filesModal.files.length} file{filesModal.files.length === 1 ? '' : 's'}
            </span>
            <div className="btn-row">
              {filesModal.category ? (
                <button
                  type="button"
                  className="btn btn-blue"
                  onClick={() => api.downloadBackup(filesModal.category.id, filesModal.category.slug).catch((e) => setFilesModal((p) => ({ ...p, error: e.message })))}
                >
                  <Download size={15} aria-hidden="true" />
                  Download Backup
                </button>
              ) : null}
              <button
                type="button"
                className="btn btn-outline"
                onClick={() => setFilesModal({ open: false, category: null, files: [], error: '' })}
              >
                Close
              </button>
            </div>
          </div>
        }
      >
        {filesModal.error ? (
          <div className="alert alert-error" role="alert">
            <span>{filesModal.error}</span>
          </div>
        ) : null}
        {filesModal.files.length === 0 ? (
          <p>No files uploaded in this category yet.</p>
        ) : (
          <div style={{ display: 'grid', gap: '1rem' }}>
            {filesModal.files.map((doc) => {
              const addedDate = doc.uploaded_at
                ? new Date(doc.uploaded_at).toLocaleString(undefined, {
                    day: '2-digit',
                    month: 'short',
                    year: 'numeric',
                    hour: '2-digit',
                    minute: '2-digit',
                  })
                : '';
              const excCount = (doc.doc_metadata?.ai_exceptions || []).length;
              return (
                <div
                  key={doc.id}
                  style={{
                    border: '1px solid var(--border)',
                    borderRadius: '10px',
                    padding: '1rem 1.15rem',
                    background: 'var(--surface)',
                  }}
                >
                  <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'flex-start', gap: '0.75rem' }}>
                    <div style={{ display: 'flex', alignItems: 'flex-start', gap: '0.6rem', minWidth: 0 }}>
                      <FileText size={18} style={{ color: 'var(--accent)', flexShrink: 0, marginTop: '2px' }} aria-hidden="true" />
                      <div style={{ minWidth: 0 }}>
                        <strong style={{ wordBreak: 'break-word', fontSize: '0.96rem' }}>
                          {doc.original_filename}
                        </strong>
                        <div className="field-hint" style={{ marginTop: '0.2rem' }}>
                          {(doc.file_size / 1024).toFixed(2)} KB • Added: {addedDate} • {doc.page_count} pg / {doc.chunk_count} chunks
                          {doc.doc_metadata?.raw_text_override ? ' • Edited/Redacted' : ''}
                          {excCount > 0 ? ` • ${excCount} AI Exception(s)` : ''}
                        </div>
                      </div>
                    </div>

                    <div style={{ display: 'flex', flexWrap: 'wrap', gap: '0.35rem', justifyContent: 'flex-end', flexShrink: 0 }}>
                      {(doc.content_markings || ['General']).map((m) => (
                        <span key={m} className="badge badge-slate">
                          {m}
                        </span>
                      ))}
                    </div>
                  </div>

                  {/* Quick Content Marking Checkboxes */}
                  <div className="checkbox-row" style={{ marginTop: '0.6rem', gap: '0.85rem' }}>
                    {CONTENT_MARKING_OPTIONS.map((opt) => (
                      <label key={opt.value} style={{ display: 'inline-flex', alignItems: 'center', gap: '0.35rem', fontSize: '0.78rem', cursor: 'pointer' }}>
                        <input
                          type="checkbox"
                          checked={(doc.content_markings || []).includes(opt.value)}
                          onChange={() => handleToggleFileMarking(doc, opt.value)}
                        />
                        {opt.value}
                      </label>
                    ))}
                  </div>

                  {/* File Card Action Buttons (Edit Raw Text, Redact Text, AI Exceptions, Delete) */}
                  <div className="btn-row" style={{ marginTop: '0.8rem' }}>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => handleOpenRawEditor(doc)}
                    >
                      <Edit3 size={14} aria-hidden="true" />
                      Edit Raw Text
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => handleOpenRedactPane(doc)}
                    >
                      <FileText size={14} aria-hidden="true" />
                      Redact Text
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => handleOpenExceptionsPane(doc)}
                    >
                      <ShieldAlert size={14} aria-hidden="true" />
                      AI Exceptions {excCount > 0 ? `(${excCount})` : ''}
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline btn-sm"
                      onClick={() => openChunksModal(filesModal.category, doc.id)}
                    >
                      <Database size={14} aria-hidden="true" />
                      View Chunks ({doc.chunk_count})
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline-accent btn-sm"
                      onClick={() => api.downloadFile(doc.category_id, doc.id, doc.original_filename).catch((e) => setFilesModal((p) => ({ ...p, error: e.message })))}
                    >
                      <Download size={14} aria-hidden="true" />
                      Download
                    </button>
                    <button
                      type="button"
                      className="btn btn-outline-danger btn-sm"
                      onClick={() => handleDeleteFile(doc)}
                    >
                      <Trash2 size={14} aria-hidden="true" />
                      Delete
                    </button>
                  </div>

                  {/* Inline Action Editors */}
                  {fileActionPane.doc?.id === doc.id && fileActionPane.mode === 'edit_raw' ? (
                    <div style={{ marginTop: '0.9rem', padding: '0.9rem', background: 'var(--surface-muted)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                      <label htmlFor={`raw_${doc.id}`} className="field-label">
                        Edit Extracted Raw Text (updates chunks &amp; vector index on save)
                      </label>
                      <textarea
                        id={`raw_${doc.id}`}
                        style={{ minHeight: '220px', fontFamily: 'monospace', fontSize: '0.82rem', marginTop: '0.4rem' }}
                        value={fileActionPane.text}
                        onChange={(e) => setFileActionPane((p) => ({ ...p, text: e.target.value }))}
                      />
                      <div className="btn-row" style={{ marginTop: '0.6rem' }}>
                        <button type="button" className="btn btn-green btn-sm" disabled={fileActionPane.saving} onClick={handleSaveRawText}>
                          {fileActionPane.saving ? 'Saving & Re-indexing...' : 'Save Raw Text & Re-Index'}
                        </button>
                        <button type="button" className="btn btn-outline btn-sm" onClick={() => setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false })}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {fileActionPane.doc?.id === doc.id && fileActionPane.mode === 'redact' ? (
                    <div style={{ marginTop: '0.9rem', padding: '0.9rem', background: 'var(--surface-muted)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                      <div className="field-label">Redact Sensitive Text Using Category Redaction Rulebook</div>
                      <p className="field-hint" style={{ margin: '0.25rem 0 0.6rem' }}>
                        Applies all active regex redaction rules (PAN, Aadhaar, Card, etc.) plus any optional phrase below, then re-indexes the document.
                      </p>
                      <input
                        type="text"
                        placeholder="Optional exact phrase or term to redact (e.g., confidential client name)"
                        value={fileActionPane.customPhrase}
                        onChange={(e) => setFileActionPane((p) => ({ ...p, customPhrase: e.target.value }))}
                      />
                      <div className="btn-row" style={{ marginTop: '0.6rem' }}>
                        <button type="button" className="btn btn-amber btn-sm" disabled={fileActionPane.saving} onClick={handleApplyRedact}>
                          {fileActionPane.saving ? 'Redacting & Re-indexing...' : 'Apply Redaction & Re-Index'}
                        </button>
                        <button type="button" className="btn btn-outline btn-sm" onClick={() => setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false })}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : null}

                  {fileActionPane.doc?.id === doc.id && fileActionPane.mode === 'exceptions' ? (
                    <div style={{ marginTop: '0.9rem', padding: '0.9rem', background: 'var(--surface-muted)', borderRadius: '8px', border: '1px solid var(--border)' }}>
                      <label htmlFor={`exc_${doc.id}`} className="field-label">
                        Document AI Exceptions &amp; Guardrail Overrides (one rule per line)
                      </label>
                      <textarea
                        id={`exc_${doc.id}`}
                        style={{ minHeight: '110px', marginTop: '0.4rem' }}
                        placeholder="e.g., Do not quote promotional rates from 2025; always mention 18% GST applicability."
                        value={fileActionPane.exceptionsText}
                        onChange={(e) => setFileActionPane((p) => ({ ...p, exceptionsText: e.target.value }))}
                      />
                      <div className="btn-row" style={{ marginTop: '0.6rem' }}>
                        <button type="button" className="btn btn-primary btn-sm" disabled={fileActionPane.saving} onClick={handleSaveExceptions}>
                          {fileActionPane.saving ? 'Saving...' : 'Save AI Exceptions & Re-Index'}
                        </button>
                        <button type="button" className="btn btn-outline btn-sm" onClick={() => setFileActionPane({ mode: '', doc: null, text: '', exceptionsText: '', customPhrase: '', saving: false })}>
                          Cancel
                        </button>
                      </div>
                    </div>
                  ) : null}
                </div>
              );
            })}
          </div>
        )}
      </ModalDialog>

      {/* Chunks Inspector Modal */}
      <ModalDialog
        open={chunksModal.open}
        onClose={() => setChunksModal((p) => ({ ...p, open: false }))}
        title={`Indexed Chunks — ${chunksModal.category?.name || ''} (${chunksModal.total} chunks)`}
        footer={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setChunksModal((p) => ({ ...p, open: false }))}
          >
            Close
          </button>
        }
      >
        <div style={{ display: 'flex', gap: '0.6rem', marginBottom: '1rem' }}>
          <input
            type="search"
            aria-label="Filter chunks by keyword or section"
            placeholder="Search chunk text or section..."
            value={chunksModal.query}
            onChange={(e) => setChunksModal((p) => ({ ...p, query: e.target.value }))}
            onKeyDown={(e) => {
              if (e.key === 'Enter') openChunksModal(chunksModal.category, chunksModal.docId, chunksModal.query);
            }}
          />
          <button
            type="button"
            className="btn btn-primary btn-sm"
            onClick={() => openChunksModal(chunksModal.category, chunksModal.docId, chunksModal.query)}
          >
            Filter
          </button>
        </div>

        {chunksModal.loading ? (
          <p>Loading indexed chunks...</p>
        ) : chunksModal.chunks.length === 0 ? (
          <p className="field-hint">No indexed chunks found. Build or update the index first.</p>
        ) : (
          <div style={{ display: 'grid', gap: '0.75rem' }}>
            {chunksModal.chunks.map((ch) => (
              <div
                key={ch.chunk_id}
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  padding: '0.8rem 1rem',
                  background: 'var(--surface-muted)',
                }}
              >
                <div style={{ display: 'flex', justifyContent: 'space-between', flexWrap: 'wrap', gap: '0.4rem', marginBottom: '0.35rem' }}>
                  <strong>
                    Chunk #{ch.index} • {ch.filename} (p.{ch.page})
                  </strong>
                  <div style={{ display: 'flex', gap: '0.3rem', flexWrap: 'wrap' }}>
                    <span className="badge badge-purple">{ch.content_markings}</span>
                    {ch.clause_codes ? <span className="badge badge-blue">{ch.clause_codes}</span> : null}
                  </div>
                </div>
                <div style={{ fontSize: '0.82rem', fontWeight: 600, color: 'var(--accent)', marginBottom: '0.3rem' }}>
                  {ch.section}
                </div>
                <pre style={{ whiteSpace: 'pre-wrap', margin: 0, fontSize: '0.8rem', fontFamily: 'inherit', color: 'var(--text)' }}>
                  {ch.text}
                </pre>
              </div>
            ))}
          </div>
        )}
      </ModalDialog>

      {/* 4-Step Verifier Modal */}
      <ModalDialog
        open={verifierModal.open}
        onClose={() => setVerifierModal({ open: false, report: null })}
        title={`4-Step Verifier — ${verifierModal.report?.category_name || ''}`}
        footer={
          <button
            type="button"
            className="btn btn-primary"
            onClick={() => setVerifierModal({ open: false, report: null })}
          >
            Close
          </button>
        }
      >
        {verifierModal.report ? (
          <div style={{ display: 'grid', gap: '0.75rem' }}>
            <div className="alert alert-info">
              <strong>Overall Integrity Status: {verifierModal.report.overall_status}</strong>
            </div>
            {verifierModal.report.steps.map((s) => (
              <div
                key={s.step}
                style={{
                  border: '1px solid var(--border)',
                  borderRadius: '8px',
                  padding: '0.85rem 1rem',
                  display: 'flex',
                  justifyContent: 'space-between',
                  gap: '1rem',
                  alignItems: 'flex-start',
                }}
              >
                <div>
                  <strong>
                    Step {s.step}: {s.name}
                  </strong>
                  <div className="field-hint" style={{ marginTop: '0.25rem' }}>{s.detail}</div>
                </div>
                <span className={`badge ${s.status === 'PASS' ? 'badge-green' : s.status === 'WARN' ? 'badge-amber' : 'badge-red'}`}>
                  <CheckCircle2 size={12} aria-hidden="true" /> {s.status}
                </span>
              </div>
            ))}
          </div>
        ) : null}
      </ModalDialog>

      {/* Destructive Confirmation Modal */}
      <ModalDialog
        open={confirmModal.open}
        onClose={() => setConfirmModal({ open: false, type: '', category: null })}
        title={
          confirmModal.type === 'delete_cat'
            ? `Delete Category "${confirmModal.category?.name || ''}"?`
            : `Delete Index for "${confirmModal.category?.name || ''}"?`
        }
        maxWidth="520px"
        footer={
          <>
            <button
              type="button"
              className="btn btn-outline"
              autoFocus
              onClick={() => setConfirmModal({ open: false, type: '', category: null })}
            >
              Cancel
            </button>
            <button
              type="button"
              className="btn btn-red"
              onClick={() => handleIndexAction(confirmModal.category, confirmModal.type === 'delete_cat' ? 'delete_cat' : 'delete_index')}
            >
              {confirmModal.type === 'delete_cat' ? 'Delete Index & Category' : 'Delete Vector Index'}
            </button>
          </>
        }
      >
        <p style={{ margin: 0 }}>
          {confirmModal.type === 'delete_cat'
            ? 'This will delete the vector & BM25 index first, then permanently delete all uploaded files, QA corrections, and metadata for this category.'
            : 'This will purge the ChromaDB vectors and BM25 index while preserving your uploaded source documents so you can rebuild the index later.'}
        </p>
      </ModalDialog>
    </div>
  );
}

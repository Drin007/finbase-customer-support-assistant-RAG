import { useId, useState } from 'react';
import { Edit3, Plus, ShieldCheck, Trash2 } from 'lucide-react';
import { api } from '../services/api';

const EMPTY_PROFILE = {
  id: '',
  name: '',
  description: '',
  strictness: 'strict',
  require_citations: true,
  block_speculation: true,
  mandatory_disclaimer: '',
  rulesText: '',
  redaction_rules: [],
};

export default function ComplianceTab({ complianceProfiles, onRefresh }) {
  const [form, setForm] = useState(EMPTY_PROFILE);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState({ type: '', text: '' });

  const nameId = useId();
  const descId = useId();
  const strictId = useId();
  const discId = useId();
  const rulesId = useId();

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMsg({ type: '', text: '' });
    const rules = form.rulesText
      .split('\n')
      .map((s) => s.trim())
      .filter(Boolean);
    try {
      await api.saveCompliance({
        id: form.id || undefined,
        name: form.name.trim(),
        description: form.description.trim(),
        strictness: form.strictness,
        require_citations: form.require_citations,
        block_speculation: form.block_speculation,
        mandatory_disclaimer: form.mandatory_disclaimer.trim(),
        rules,
        redaction_rules: form.redaction_rules || [],
      });
      setMsg({ type: 'success', text: `Saved compliance profile "${form.name}".` });
      setForm(EMPTY_PROFILE);
      await onRefresh();
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleEdit = (cp) => {
    setForm({
      id: cp.id,
      name: cp.name,
      description: cp.description || '',
      strictness: cp.strictness || 'strict',
      require_citations: !!cp.require_citations,
      block_speculation: !!cp.block_speculation,
      mandatory_disclaimer: cp.mandatory_disclaimer || '',
      rulesText: (cp.rules || []).join('\n'),
      redaction_rules: cp.redaction_rules || [],
    });
  };

  const handleDelete = async (cp) => {
    try {
      await api.deleteCompliance(cp.id);
      setMsg({ type: 'success', text: `Deleted compliance profile "${cp.name}".` });
      if (form.id === cp.id) setForm(EMPTY_PROFILE);
      await onRefresh();
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="split-grid-2">
      <section className="card" aria-labelledby="comp-form-heading">
        <div className="card-header">
          <h2 id="comp-form-heading" className="card-title">
            <ShieldCheck size={19} aria-hidden="true" />
            {form.id ? `Edit Profile: ${form.name}` : 'Create Compliance Profile'}
          </h2>
          {form.id ? (
            <button type="button" className="btn btn-outline btn-sm" onClick={() => setForm(EMPTY_PROFILE)}>
              New Profile
            </button>
          ) : null}
        </div>

        {msg.text ? (
          <div className={`alert ${msg.type === 'error' ? 'alert-error' : 'alert-success'}`} role="status">
            <span>{msg.text}</span>
          </div>
        ) : null}

        <form onSubmit={handleSave}>
          <div className="field">
            <label htmlFor={nameId}>Profile Name</label>
            <input
              id={nameId}
              type="text"
              required
              placeholder="e.g., RBI FinTech Disclosure & PII Masking"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={descId}>Description</label>
            <input
              id={descId}
              type="text"
              placeholder="Purpose and regulatory scope"
              value={form.description}
              onChange={(e) => setForm({ ...form, description: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={strictId}>Enforcement Strictness</label>
            <select
              id={strictId}
              value={form.strictness}
              onChange={(e) => setForm({ ...form, strictness: e.target.value })}
            >
              <option value="strict">Strict (Zero speculation, mandatory citations)</option>
              <option value="balanced">Balanced (Citations + operational clarity)</option>
              <option value="advisory">Advisory (Informational guardrails)</option>
            </select>
          </div>

          <div className="checkbox-row" style={{ marginBottom: '0.9rem' }}>
            <label className="checkbox-item">
              <input
                type="checkbox"
                checked={form.require_citations}
                onChange={(e) => setForm({ ...form, require_citations: e.target.checked })}
              />
              Require Document &amp; Section Citations
            </label>
            <label className="checkbox-item">
              <input
                type="checkbox"
                checked={form.block_speculation}
                onChange={(e) => setForm({ ...form, block_speculation: e.target.checked })}
              />
              Block Speculation / Abstain on Gaps
            </label>
          </div>

          <div className="field">
            <label htmlFor={rulesId}>Compliance Rules (one per line)</label>
            <textarea
              id={rulesId}
              placeholder="Cite exact clause numbers&#10;State GST applicability explicitly"
              value={form.rulesText}
              onChange={(e) => setForm({ ...form, rulesText: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={discId}>Mandatory Footer Disclaimer</label>
            <input
              id={discId}
              type="text"
              placeholder="Appended automatically to grounded answers"
              value={form.mandatory_disclaimer}
              onChange={(e) => setForm({ ...form, mandatory_disclaimer: e.target.value })}
            />
          </div>

          <button type="submit" className="btn btn-primary btn-full" disabled={saving}>
            <Plus size={16} aria-hidden="true" />
            {saving ? 'Saving...' : form.id ? 'Update Compliance Profile' : 'Create Compliance Profile'}
          </button>
        </form>
      </section>

      <section className="card" aria-labelledby="comp-list-heading">
        <div className="card-header">
          <h2 id="comp-list-heading" className="card-title">
            Compliance Profiles ({complianceProfiles.length})
          </h2>
        </div>

        <div style={{ display: 'grid', gap: '0.85rem' }}>
          {complianceProfiles.map((cp) => (
            <div
              key={cp.id}
              style={{
                border: '1px solid var(--border)',
                borderRadius: '10px',
                padding: '0.95rem 1rem',
                background: 'var(--surface-muted)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                <div>
                  <strong>{cp.name}</strong>{' '}
                  <span className={`badge ${cp.strictness === 'strict' ? 'badge-red' : 'badge-blue'}`}>
                    {cp.strictness}
                  </span>
                  <div className="field-hint">{cp.description}</div>
                </div>
                <div className="btn-row">
                  <button type="button" className="btn btn-outline btn-sm" onClick={() => handleEdit(cp)}>
                    <Edit3 size={13} aria-hidden="true" /> Edit
                  </button>
                  <button type="button" className="btn btn-outline-danger btn-sm" onClick={() => handleDelete(cp)}>
                    <Trash2 size={13} aria-hidden="true" /> Delete
                  </button>
                </div>
              </div>
              {cp.rules?.length ? (
                <ul style={{ margin: '0.55rem 0 0 1.2rem', padding: 0, fontSize: '0.83rem', color: 'var(--text-muted)' }}>
                  {cp.rules.map((r, i) => (
                    <li key={i}>{r}</li>
                  ))}
                </ul>
              ) : null}
              {cp.mandatory_disclaimer ? (
                <div className="field-hint" style={{ marginTop: '0.45rem', fontStyle: 'italic' }}>
                  Disclaimer: {cp.mandatory_disclaimer}
                </div>
              ) : null}
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

import { useId, useState } from 'react';
import { CheckCircle2, Edit3, Plus, Trash2, Users } from 'lucide-react';
import { api } from '../services/api';

const EMPTY_FORM = {
  id: '',
  name: '',
  role_title: '',
  tone: '',
  response_style: 'Structured bullets with cited policy clauses',
  system_instructions: '',
  is_default: false,
};

export default function PersonaEngineTab({ personas, onRefresh }) {
  const [form, setForm] = useState(EMPTY_FORM);
  const [saving, setSaving] = useState(false);
  const [msg, setMsg] = useState({ type: '', text: '' });

  const nameId = useId();
  const roleId = useId();
  const toneId = useId();
  const styleId = useId();
  const instrId = useId();

  const handleSave = async (e) => {
    e.preventDefault();
    setSaving(true);
    setMsg({ type: '', text: '' });
    try {
      await api.savePersona({
        id: form.id || undefined,
        name: form.name.trim(),
        role_title: form.role_title.trim(),
        tone: form.tone.trim(),
        response_style: form.response_style.trim(),
        system_instructions: form.system_instructions.trim(),
        is_default: form.is_default,
      });
      setMsg({ type: 'success', text: `Saved persona "${form.name}".` });
      setForm(EMPTY_FORM);
      await onRefresh();
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setSaving(false);
    }
  };

  const handleDelete = async (p) => {
    try {
      await api.deletePersona(p.id);
      setMsg({ type: 'success', text: `Deleted persona "${p.name}".` });
      if (form.id === p.id) setForm(EMPTY_FORM);
      await onRefresh();
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  return (
    <div className="split-grid-2">
      <section className="card" aria-labelledby="persona-form-heading">
        <div className="card-header">
          <h2 id="persona-form-heading" className="card-title">
            <Users size={19} aria-hidden="true" />
            {form.id ? `Edit Persona: ${form.name}` : 'Create AI Persona'}
          </h2>
          {form.id ? (
            <button type="button" className="btn btn-outline btn-sm" onClick={() => setForm(EMPTY_FORM)}>
              New Persona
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
            <label htmlFor={nameId}>Persona Name</label>
            <input
              id={nameId}
              type="text"
              required
              placeholder="e.g., Empathetic Customer Specialist"
              value={form.name}
              onChange={(e) => setForm({ ...form, name: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={roleId}>Role / Title</label>
            <input
              id={roleId}
              type="text"
              required
              placeholder="e.g., Senior FinTech Resolution Officer"
              value={form.role_title}
              onChange={(e) => setForm({ ...form, role_title: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={toneId}>Communication Tone</label>
            <input
              id={toneId}
              type="text"
              required
              placeholder="e.g., Warm, calm, concise, and factual"
              value={form.tone}
              onChange={(e) => setForm({ ...form, tone: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={styleId}>Response Style</label>
            <input
              id={styleId}
              type="text"
              required
              value={form.response_style}
              onChange={(e) => setForm({ ...form, response_style: e.target.value })}
            />
          </div>

          <div className="field">
            <label htmlFor={instrId}>Orchestration System Instructions</label>
            <textarea
              id={instrId}
              required
              placeholder="Describe how this persona should frame answers while remaining strictly grounded in retrieved chunks..."
              value={form.system_instructions}
              onChange={(e) => setForm({ ...form, system_instructions: e.target.value })}
            />
          </div>

          <label className="checkbox-item" style={{ marginBottom: '1rem' }}>
            <input
              type="checkbox"
              checked={form.is_default}
              onChange={(e) => setForm({ ...form, is_default: e.target.checked })}
            />
            <span>Set as global default persona (when category has no auto-assigned persona)</span>
          </label>

          <button type="submit" className="btn btn-primary btn-full" disabled={saving}>
            <Plus size={16} aria-hidden="true" />
            {saving ? 'Saving...' : form.id ? 'Update Persona' : 'Create Persona'}
          </button>
        </form>
      </section>

      <section className="card" aria-labelledby="persona-list-heading">
        <div className="card-header">
          <h2 id="persona-list-heading" className="card-title">
            Configured Personas ({personas.length})
          </h2>
        </div>

        <div style={{ display: 'grid', gap: '0.85rem' }}>
          {personas.map((p) => (
            <div
              key={p.id}
              style={{
                border: '1px solid var(--border)',
                borderRadius: '10px',
                padding: '0.95rem 1rem',
                background: 'var(--surface-muted)',
              }}
            >
              <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', gap: '0.5rem', flexWrap: 'wrap' }}>
                <div>
                  <strong>{p.name}</strong>{' '}
                  {p.is_default ? (
                    <span className="badge badge-green">
                      <CheckCircle2 size={11} aria-hidden="true" /> Default
                    </span>
                  ) : null}
                  <div className="field-hint">{p.role_title} • Tone: {p.tone}</div>
                </div>
                <div className="btn-row">
                  <button
                    type="button"
                    className="btn btn-outline btn-sm"
                    onClick={() => setForm({ ...p, is_default: !!p.is_default })}
                  >
                    <Edit3 size={13} aria-hidden="true" /> Edit
                  </button>
                  <button
                    type="button"
                    className="btn btn-outline-danger btn-sm"
                    onClick={() => handleDelete(p)}
                  >
                    <Trash2 size={13} aria-hidden="true" /> Delete
                  </button>
                </div>
              </div>
              <p style={{ margin: '0.5rem 0 0', fontSize: '0.84rem', color: 'var(--text-muted)' }}>
                {p.system_instructions}
              </p>
            </div>
          ))}
        </div>
      </section>
    </div>
  );
}

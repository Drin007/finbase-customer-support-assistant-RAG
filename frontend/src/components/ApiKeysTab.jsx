import { useEffect, useId, useState } from 'react';
import { CheckCircle2, KeyRound, RefreshCw, Trash2 } from 'lucide-react';
import { api } from '../services/api';

export default function ApiKeysTab({ akmStatus, onRefreshAkm }) {
  const [geminiKey, setGeminiKey] = useState('');
  const [groqKey, setGroqKey] = useState('');
  const [modelsByProvider, setModelsByProvider] = useState({ gemini: [], groq: [] });
  const [loadingProv, setLoadingProv] = useState('');
  const [msg, setMsg] = useState({ type: '', text: '' });

  const gemId = useId();
  const groqId = useId();

  const loadModels = async (prov, refresh = false) => {
    setLoadingProv(prov);
    try {
      const res = await api.fetchAkmModels(prov, refresh);
      setModelsByProvider((prev) => ({ ...prev, [prov]: res.models || [] }));
      if (!res.connected && res.error) {
        setMsg({ type: 'error', text: `${prov.toUpperCase()}: ${res.error}` });
      }
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setLoadingProv('');
    }
  };

  useEffect(() => {
    if (akmStatus?.providers?.gemini?.configured) loadModels('gemini');
    if (akmStatus?.providers?.groq?.configured) loadModels('groq');
  }, [akmStatus?.providers?.gemini?.configured, akmStatus?.providers?.groq?.configured]);

  const handleSaveKey = async (prov, keyVal) => {
    if (!keyVal.trim()) return;
    setLoadingProv(prov);
    setMsg({ type: '', text: '' });
    try {
      const res = await api.saveAkmKey(prov, keyVal.trim());
      if (prov === 'gemini') setGeminiKey('');
      else setGroqKey('');
      setModelsByProvider((prev) => ({ ...prev, [prov]: res.discovery?.models || [] }));
      await onRefreshAkm();
      setMsg({
        type: res.discovery?.connected ? 'success' : 'error',
        text: res.discovery?.connected
          ? `${prov.toUpperCase()} connected! Discovered ${res.discovery.models.length} live models via AKM.`
          : res.discovery?.error || `Saved key, but model discovery failed.`,
      });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    } finally {
      setLoadingProv('');
    }
  };

  const handleDeleteKey = async (prov) => {
    try {
      await api.deleteAkmKey(prov);
      setModelsByProvider((prev) => ({ ...prev, [prov]: [] }));
      await onRefreshAkm();
      setMsg({ type: 'success', text: `Removed ${prov.toUpperCase()} API key from AKM.` });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const handleSetDefault = async (prov, modelId) => {
    try {
      await api.setAkmDefaults(prov, modelId);
      await onRefreshAkm();
      setMsg({ type: 'success', text: `Active default set to ${prov.toUpperCase()} → ${modelId}.` });
    } catch (err) {
      setMsg({ type: 'error', text: err.message });
    }
  };

  const renderProviderCard = (prov, label, inputId, val, setVal, placeholder) => {
    const info = akmStatus?.providers?.[prov] || {};
    const models = modelsByProvider[prov] || [];
    const isBusy = loadingProv === prov;

    return (
      <section className="card" aria-labelledby={`${prov}-akm-heading`}>
        <div className="card-header">
          <h2 id={`${prov}-akm-heading`} className="card-title">
            <KeyRound size={18} aria-hidden="true" />
            {label}
          </h2>
          <span className={`badge ${info.configured ? 'badge-green' : 'badge-amber'}`}>
            {info.configured ? `Connected (${info.masked_key})` : 'Not Configured'}
          </span>
        </div>

        <div className="field">
          <label htmlFor={inputId}>API Key (stored locally in AKM, never hardcoded)</label>
          <div style={{ display: 'flex', gap: '0.55rem' }}>
            <input
              id={inputId}
              type="password"
              autoComplete="off"
              placeholder={info.configured ? `Current: ${info.masked_key} (paste new key to replace)` : placeholder}
              value={val}
              onChange={(e) => setVal(e.target.value)}
            />
            <button
              type="button"
              className="btn btn-primary"
              disabled={isBusy || !val.trim()}
              onClick={() => handleSaveKey(prov, val)}
            >
              {isBusy ? 'Connecting...' : 'Save & Connect'}
            </button>
          </div>
        </div>

        {info.configured ? (
          <div>
            <div className="btn-row" style={{ marginBottom: '0.75rem' }}>
              <button
                type="button"
                className="btn btn-outline btn-sm"
                disabled={isBusy}
                onClick={() => loadModels(prov, true)}
              >
                <RefreshCw size={13} aria-hidden="true" />
                Refresh Live Models ({models.length})
              </button>
              <button
                type="button"
                className="btn btn-outline-danger btn-sm"
                onClick={() => handleDeleteKey(prov)}
              >
                <Trash2 size={13} aria-hidden="true" />
                Remove Key
              </button>
            </div>

            {models.length > 0 ? (
              <div className="field" style={{ marginBottom: 0 }}>
                <label htmlFor={`${prov}-default-model`}>Discovered Models (AKM Live API)</label>
                <div style={{ display: 'flex', gap: '0.55rem' }}>
                  <select
                    id={`${prov}-default-model`}
                    value={akmStatus?.default_provider === prov ? akmStatus.default_model : models[0].id}
                    onChange={(e) => handleSetDefault(prov, e.target.value)}
                  >
                    {models.map((m) => (
                      <option key={m.id} value={m.id}>
                        {m.display_name || m.id}
                      </option>
                    ))}
                  </select>
                  <button
                    type="button"
                    className="btn btn-green btn-sm"
                    onClick={() => {
                      const sel = document.getElementById(`${prov}-default-model`);
                      if (sel?.value) handleSetDefault(prov, sel.value);
                    }}
                  >
                    <CheckCircle2 size={14} aria-hidden="true" />
                    Use Default
                  </button>
                </div>
              </div>
            ) : null}
          </div>
        ) : null}
      </section>
    );
  };

  return (
    <div>
      <div className="card">
        <div style={{ display: 'flex', justifyContent: 'space-between', alignItems: 'center', flexWrap: 'wrap', gap: '0.75rem' }}>
          <div>
            <h2 className="card-title">API Key Manager (AKM) &amp; Live Model Discovery</h2>
            <p className="brand-subtitle">
              Keys are stored securely in local AKM configuration or environment variables — zero hardcoded credentials or static model lists.
            </p>
          </div>
          <span className={`status-pill ${akmStatus?.akm_connected ? 'connected' : 'warning'}`}>
            <span className="status-dot" />
            {akmStatus?.akm_connected
              ? `AKM Active • Default: ${akmStatus.default_provider?.toUpperCase()} (${akmStatus.default_model || 'auto'})`
              : 'AKM: Add Gemini or Groq API Key'}
          </span>
        </div>
      </div>

      {msg.text ? (
        <div className={`alert ${msg.type === 'error' ? 'alert-error' : 'alert-success'}`} role="status">
          <span>{msg.text}</span>
        </div>
      ) : null}

      <div className="split-grid-2">
        {renderProviderCard('gemini', 'Google Gemini API', gemId, geminiKey, setGeminiKey, 'AIza...')}
        {renderProviderCard('groq', 'Groq Cloud API', groqId, groqKey, setGroqKey, 'gsk_...')}
      </div>
    </div>
  );
}

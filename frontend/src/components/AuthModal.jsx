import { useEffect, useId, useState } from 'react';
import { LogIn, ShieldCheck, UserPlus } from 'lucide-react';
import { api, setAuthToken } from '../services/api';
import ModalDialog from './ModalDialog';

export default function AuthModal({ open, initialMode = 'login', onClose, onAuthenticated }) {
  const [mode, setMode] = useState(initialMode);
  const [username, setUsername] = useState('');
  const [password, setPassword] = useState('');
  const [fullName, setFullName] = useState('');
  const [role, setRole] = useState('basic');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  useEffect(() => {
    if (open) {
      setMode(initialMode);
      setError('');
    }
  }, [open, initialMode]);

  const unameId = useId();
  const pwdId = useId();
  const nameId = useId();
  const roleId = useId();

  const submitAuth = async (e) => {
    e.preventDefault();
    setError('');
    setBusy(true);
    try {
      const res =
        mode === 'login'
          ? await api.login(username.trim(), password)
          : await api.register(username.trim(), password, fullName.trim(), role);
      setAuthToken(res.access_token);
      onAuthenticated(res.user);
      setPassword('');
      onClose();
    } catch (err) {
      setError(err.message || 'Authentication failed');
    } finally {
      setBusy(false);
    }
  };

  const quickFillDemo = async (u, p) => {
    setMode('login');
    setUsername(u);
    setPassword(p);
    setError('');
    setBusy(true);
    try {
      const res = await api.login(u, p);
      setAuthToken(res.access_token);
      onAuthenticated(res.user);
      onClose();
    } catch (err) {
      setError(err.message);
    } finally {
      setBusy(false);
    }
  };

  return (
    <ModalDialog
      open={open}
      onClose={onClose}
      title={mode === 'login' ? 'Sign In to FinBase RAG Studio' : 'Create FinBase Account'}
      maxWidth="480px"
    >
      <div className="btn-row" style={{ marginBottom: '1rem' }}>
        <button
          type="button"
          className={`btn btn-sm ${mode === 'login' ? 'btn-primary' : 'btn-outline'}`}
          onClick={() => { setMode('login'); setError(''); }}
        >
          <LogIn size={14} aria-hidden="true" />
          Sign In
        </button>
        <button
          type="button"
          className={`btn btn-sm ${mode === 'signup' ? 'btn-primary' : 'btn-outline'}`}
          onClick={() => { setMode('signup'); setError(''); }}
        >
          <UserPlus size={14} aria-hidden="true" />
          Sign Up
        </button>
      </div>

      {error ? (
        <div className="alert alert-error" role="alert">
          <span>{error}</span>
        </div>
      ) : null}

      <form onSubmit={submitAuth}>
        <div className="field">
          <label htmlFor={unameId}>Username</label>
          <input
            id={unameId}
            type="text"
            required
            autoComplete="username"
            placeholder="e.g., finbase_admin"
            value={username}
            onChange={(e) => setUsername(e.target.value)}
          />
        </div>

        {mode === 'signup' ? (
          <>
            <div className="field">
              <label htmlFor={nameId}>Full Name</label>
              <input
                id={nameId}
                type="text"
                autoComplete="name"
                placeholder="Your name"
                value={fullName}
                onChange={(e) => setFullName(e.target.value)}
              />
            </div>
            <div className="field">
              <label htmlFor={roleId}>Account Tier</label>
              <select id={roleId} value={role} onChange={(e) => setRole(e.target.value)}>
                <option value="basic">Basic User (Public RAG Access)</option>
                <option value="business">Business User (Business + Public RAG)</option>
              </select>
            </div>
          </>
        ) : null}

        <div className="field">
          <label htmlFor={pwdId}>Password</label>
          <input
            id={pwdId}
            type="password"
            required
            autoComplete={mode === 'login' ? 'current-password' : 'new-password'}
            placeholder="Enter password"
            value={password}
            onChange={(e) => setPassword(e.target.value)}
          />
        </div>

        <button type="submit" className="btn btn-primary btn-full" disabled={busy}>
          {busy ? 'Authenticating...' : mode === 'login' ? 'Sign In' : 'Create Account'}
        </button>
      </form>

      <div style={{ marginTop: '1.15rem', paddingTop: '0.9rem', borderTop: '1px solid var(--border)' }}>
        <div className="field-hint" style={{ display: 'flex', alignItems: 'center', gap: '0.35rem', marginBottom: '0.5rem' }}>
          <ShieldCheck size={14} style={{ color: 'var(--teal)' }} aria-hidden="true" />
          Quick Demo Sign-In (Role Testing):
        </div>
        <div className="btn-row">
          <button
            type="button"
            className="btn btn-outline-teal btn-sm"
            disabled={busy}
            onClick={() => quickFillDemo('finbase_admin', 'Admin@123')}
          >
            Admin
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy}
            onClick={() => quickFillDemo('business_user', 'Business@123')}
          >
            Business User
          </button>
          <button
            type="button"
            className="btn btn-outline btn-sm"
            disabled={busy}
            onClick={() => quickFillDemo('basic_user', 'Basic@123')}
          >
            Basic User
          </button>
        </div>
      </div>
    </ModalDialog>
  );
}

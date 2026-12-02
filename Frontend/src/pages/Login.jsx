import { useState } from 'react';
import { setToken } from '../services/api';

export default function Login({ onAuthenticated }) {
  const [register, setRegister] = useState(false);
  const [fullName, setFullName] = useState('');
  const [email, setEmail] = useState('');
  const [password, setPassword] = useState('');
  const [busy, setBusy] = useState(false);
  const [error, setError] = useState('');

  async function submit(event) {
    event.preventDefault();
    setBusy(true); setError('');
    try {
      const response = await window.fetch(`/api/auth/${register ? 'register' : 'login'}`, {
        method: 'POST', headers: { 'Content-Type': 'application/json' },
        body: JSON.stringify({ fullName, email, password }),
      });
      const data = await response.json();
      if (!response.ok) throw new Error(data.detail || 'Authentication failed.');
      setToken(data.accessToken);
      onAuthenticated();
    } catch (cause) {
      setError(cause.message || 'Backend unavailable.');
    } finally { setBusy(false); }
  }

  return <main className="content" style={{ maxWidth: 440, margin: '8vh auto' }}>
    <form className="card stack" onSubmit={submit}>
      <h1>PersonaGuard</h1>
      <p className="muted">{register ? 'Create your local account.' : 'Sign in to your local account.'}</p>
      {register && <label className="field"><span>Full name</span><input required value={fullName} onChange={e => setFullName(e.target.value)} /></label>}
      <label className="field"><span>Email</span><input type="email" required value={email} onChange={e => setEmail(e.target.value)} /></label>
      <label className="field"><span>Password</span><input type="password" minLength={12} required value={password} onChange={e => setPassword(e.target.value)} /></label>
      {error && <div className="notice warn" role="alert">{error}</div>}
      <button className="btn primary" disabled={busy}>{busy ? 'Please wait…' : register ? 'Create account' : 'Sign in'}</button>
      <button type="button" className="link" onClick={() => { setRegister(!register); setError(''); }}>
        {register ? 'Already have an account? Sign in' : 'Need an account? Register'}
      </button>
    </form>
  </main>;
}
